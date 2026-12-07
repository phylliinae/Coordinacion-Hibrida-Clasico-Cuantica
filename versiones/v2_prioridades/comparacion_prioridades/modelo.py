"""One election specification, two proposal transports; all times in ps."""
from dataclasses import asdict, dataclass
from importlib.metadata import version
import math

from sequence.kernel.timeline import Timeline
from sequence.kernel.event import Event
from sequence.kernel.process import Process
from sequence.topology.node import Node
from sequence.protocol import Protocol
from sequence.message import Message
from sequence.components.optical_channel import ClassicalChannel, QuantumChannel
from sequence.components.photon import Photon
from sequence.utils.encoding import polarization


@dataclass(frozen=True)
class Config:
    distance_m: float = 1000
    classical_delay_ps: int = 5_000_000
    light_speed_m_ps: float = 0.0002
    frequency_hz: float = 80_000_000
    attenuation_db_m: float = 0
    start_ps: int = 0
    stop_ps: int = 1_000_000_000
    priority_bits: int = 8

    def validate(self):
        values = asdict(self)
        if not all(math.isfinite(v) for v in values.values()):
            raise ValueError('Parameters must be finite')
        if (self.distance_m <= 0 or self.classical_delay_ps <= 0
                or self.light_speed_m_ps <= 0 or not 0 < self.frequency_hz <= 1e12
                or self.attenuation_db_m < 0 or not 0 <= self.start_ps < self.stop_ps
                or not 1 <= self.priority_bits <= 32):
            raise ValueError('Invalid channel, timing or bit-width parameters')
        for value in (self.start_ps, self.stop_ps, self.classical_delay_ps, self.priority_bits):
            if type(value) is not int:
                raise ValueError('Times and bit width must be integers')


class ElectionMessage(Message):
    def __init__(self, kind, destination, value):
        super().__init__(kind, 'election_' + destination)
        self.value = value


class ElectionNode(Node):
    """The receiving endpoint measures the actual incoming photon's state."""
    def receive_qubit(self, src, photon):
        self.protocols[0].receive_photon(src, photon)


class Election(Protocol):
    def __init__(self, node, peers, priority, mode, config, journal):
        super().__init__(node, 'election_' + node.name)
        self.peers, self.priority, self.mode = peers, priority, mode
        self.config, self.journal = config, journal
        self.proposals = {node.name: priority}
        self.confirmations = {}
        self.bits = {peer: {} for peer in peers}
        self.candidate = self.leader = self.recognized_ps = None
        node.protocols.append(self)

    def log(self, event, dst='', kind='', value=None, token=''):
        self.journal.append(dict(time_ps=self.owner.timeline.now(), event=event,
                                 node=self.owner.name, peer=dst, kind=kind,
                                 value=value, token=token))

    def send(self, dst, kind, value):
        self.owner.send_message(dst, ElectionMessage(kind, dst, value))
        self.log('classical_send', dst, kind, value)

    def start(self):
        for dst in self.peers:
            if self.mode == 'classical':
                self.send(dst, 'proposal', self.priority)
            else:
                for index in range(self.config.priority_bits):
                    when = self.owner.schedule_qubit(dst, self.owner.timeline.now())
                    process = Process(self, 'emit', [dst, index])
                    self.owner.timeline.schedule(Event(when, process))
        self.advance()

    def emit(self, dst, index):
        bit = (self.priority >> index) & 1
        token = f'{self.owner.name}:{dst}:{index}'
        photon = Photon(token, self.owner.timeline, wavelength=1550,
                        location=self.owner,
                        quantum_state=(0j, 1+0j) if bit else (1+0j, 0j))
        # Only framing is attached, never the encoded priority or decoded bit.
        photon.slot = index
        self.owner.send_qubit(dst, photon)
        self.log('photon_send', dst, 'priority_bit', bit, token)

    def receive_photon(self, src, photon):
        bit = Photon.measure(polarization['bases'][0], photon, self.owner.get_generator())
        self.log('photon_receive', src, 'priority_bit', bit, photon.name)
        self.bits[src][photon.slot] = bit
        if len(self.bits[src]) == self.config.priority_bits:
            self.proposals[src] = sum(b << i for i, b in self.bits[src].items())
            self.advance()

    def received_message(self, src, msg):
        self.log('classical_receive', src, msg.msg_type, msg.value)
        if msg.msg_type == 'proposal':
            self.proposals[src] = msg.value
        elif msg.msg_type == 'confirm':
            self.confirmations[src] = msg.value
        self.advance()
        return True

    def advance(self):
        if self.candidate is None and len(self.proposals) == len(self.peers) + 1:
            self.candidate = max(self.proposals, key=self.proposals.get)
            self.confirmations[self.owner.name] = self.candidate
            for dst in self.peers:
                self.send(dst, 'confirm', self.candidate)
        if (self.recognized_ps is None and self.candidate is not None
                and len(self.confirmations) == len(self.peers) + 1
                and all(v == self.candidate for v in self.confirmations.values())):
            self.leader = self.candidate
            self.recognized_ps = self.owner.timeline.now()
            self.log('recognize', value=self.leader)


def run(priorities, mode='classical', seed=1, config=None):
    """Return metrics and executed-event journal. Observer does not elect."""
    config = config or Config()
    config.validate()
    priorities = list(priorities)
    if (mode not in ('classical', 'hybrid') or not 1 <= len(priorities) <= 100
            or any(type(p) is not int or not 0 <= p < 2**config.priority_bits for p in priorities)
            or len(set(priorities)) != len(priorities)):
        raise ValueError('Use 1..100 nodes and unique nonnegative priorities fitting the bit width')
    timeline = Timeline(config.stop_ps)
    journal = []
    nodes = [ElectionNode(f'n{i}', timeline, seed=seed+i) for i in range(len(priorities))]
    protocols = []
    for i, node in enumerate(nodes):
        peers = [other.name for other in nodes if other is not node]
        protocols.append(Election(node, peers, priorities[i], mode, config, journal))
        for other in nodes:
            if other is node:
                continue
            ClassicalChannel(f'c_{node.name}_{other.name}', timeline, config.distance_m,
                             delay=config.classical_delay_ps).set_ends(node, other.name)
            if mode == 'hybrid':
                QuantumChannel(f'q_{node.name}_{other.name}', timeline,
                               config.attenuation_db_m, config.distance_m,
                               polarization_fidelity=1, light_speed=config.light_speed_m_ps,
                               frequency=config.frequency_hz).set_ends(node, other.name)
        timeline.schedule(Event(config.start_ps, Process(protocols[-1], 'start', [])))
    timeline.init()
    timeline.run()
    expected = nodes[priorities.index(max(priorities))].name
    recognized = [p for p in protocols if p.recognized_ps is not None]
    leaders = {p.leader for p in recognized}
    complete = len(recognized) == len(nodes) and leaders == {expected}
    count = lambda kind: sum(e['event'] == kind for e in journal)
    sent, received = count('photon_send'), count('photon_receive')
    # End-to-end absence is inferred after draining the queue, not a channel loss callback.
    drained = len(timeline.events) == 0
    metrics = dict(mode=mode, scenario='ideal' if config.attenuation_db_m == 0 else 'attenuation',
                   seed=seed, sequence_version=version('sequence'), nodes=len(nodes),
                   priorities=';'.join(map(str, priorities)), expected_leader=expected,
                   elected_leader=next(iter(leaders)) if len(leaders) == 1 else None,
                   completed=complete, recognized_nodes=len(recognized),
                   classical_sent=count('classical_send'), classical_received=count('classical_receive'),
                   quantum_transmissions=sent, photons_sent=sent, photons_received=received,
                   photons_lost_inferred=sent-received if drained else None,
                   photons_unresolved=0 if drained else sent-received,
                   latency_ps=max(p.recognized_ps for p in recognized)-config.start_ps if complete else None,
                   simulation_end_ps=timeline.now(), event_queue_drained=drained, **asdict(config))
    return metrics, journal
