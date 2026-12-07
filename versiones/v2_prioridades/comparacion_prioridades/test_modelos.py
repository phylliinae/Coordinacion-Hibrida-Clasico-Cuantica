"""Integration tests against real SeQUeNCe events, without library mocks."""
import unittest

from sequence.kernel.timeline import Timeline
from sequence.components.photon import Photon

from .modelo import Config, Election, ElectionNode, run


class ElectionTests(unittest.TestCase):
    def test_ideal_equivalence_and_event_accounting(self):
        for n in (3, 5, 7, 10):
            priorities = list(range(n, 0, -1))
            for mode in ('classical', 'hybrid'):
                with self.subTest(n=n, mode=mode):
                    metrics, journal = run(priorities, mode)
                    self.assertTrue(metrics['completed'])
                    self.assertEqual(metrics['elected_leader'], 'n0')
                    self.assertEqual(metrics['recognized_nodes'], n)
                    pairs = n*(n-1)
                    self.assertEqual(metrics['classical_sent'], pairs*(2 if mode == 'classical' else 1))
                    self.assertEqual(metrics['classical_sent'], metrics['classical_received'])
                    self.assertEqual(metrics['photons_sent'], pairs*8 if mode == 'hybrid' else 0)
                    self.assertEqual(metrics['photons_sent'], metrics['photons_received'])
                    self.assertEqual(metrics['photons_lost_inferred'], 0)
                    recognition = [e['time_ps'] for e in journal if e['event'] == 'recognize']
                    self.assertEqual(len(recognition), n)
                    self.assertEqual(metrics['latency_ps'], max(recognition))
                    self.assertEqual(metrics['simulation_end_ps'], max(e['time_ps'] for e in journal))
                    sends = [e for e in journal if e['event'] == 'classical_send']
                    receives = [e for e in journal if e['event'] == 'classical_receive']
                    for e in sends:
                        matches = [r for r in receives if r['node'] == e['peer']
                                   and r['peer'] == e['node'] and r['kind'] == e['kind']]
                        self.assertEqual(len(matches), 1)
                        self.assertEqual(matches[0]['time_ps']-e['time_ps'], 5_000_000)
                    photons = {e['token']: e for e in journal if e['event'] == 'photon_send'}
                    for e in journal:
                        if e['event'] == 'photon_receive':
                            sent = photons[e['token']]
                            self.assertNotEqual(sent['node'], e['node'])
                            self.assertEqual(e['peer'], sent['node'])
                            self.assertEqual(e['value'], sent['value'])
                            self.assertEqual(e['time_ps']-sent['time_ps'], 5_000_000)
                    # Frequency slots: eight bits at 12,500 ps separation.
                    expected = 10_000_000 + (87_500 if mode == 'hybrid' else 0)
                    self.assertEqual(metrics['latency_ps'], expected)

    def test_seed_reproducibility_and_attenuation(self):
        config = Config(attenuation_db_m=0.003)
        first = run([7, 1, 3], 'hybrid', 17, config)
        self.assertEqual(first, run([7, 1, 3], 'hybrid', 17, config))
        metrics, _ = first
        self.assertGreater(metrics['photons_lost_inferred'], 0)
        self.assertFalse(metrics['completed'])
        self.assertIsNone(metrics['latency_ps'])
        self.assertEqual(metrics['photons_sent'], metrics['photons_received']+metrics['photons_lost_inferred'])

    def test_start_offset_single_node_and_sparse_priorities(self):
        for mode in ('classical', 'hybrid'):
            metrics, _ = run([2, 200, 19], mode, config=Config(start_ps=12345))
            self.assertTrue(metrics['completed'])
            self.assertEqual(metrics['elected_leader'], 'n1')
            self.assertEqual(metrics['latency_ps'], metrics['simulation_end_ps']-12345)
            metrics, _ = run([0], mode, config=Config(start_ps=12345))
            self.assertTrue(metrics['completed'])
            self.assertEqual(metrics['latency_ps'], 0)

    def test_cutoff_does_not_label_pending_photons_as_lost(self):
        metrics, _ = run([1, 2, 3], 'hybrid', config=Config(stop_ps=100_000))
        self.assertFalse(metrics['completed'])
        self.assertFalse(metrics['event_queue_drained'])
        self.assertIsNone(metrics['photons_lost_inferred'])
        self.assertGreater(metrics['photons_unresolved'], 0)

    def test_invalid_inputs(self):
        for priorities in ([], [1, 1], [-1, 2], [256, 2], [True, 2]):
            with self.assertRaises(ValueError):
                run(priorities)
        for config in (Config(frequency_hz=0), Config(priority_bits=0), Config(distance_m=-1)):
            with self.assertRaises(ValueError):
                run([1, 2], config=config)

    def test_receiver_decodes_quantum_state_not_photon_name(self):
        timeline = Timeline()
        node = ElectionNode('receiver', timeline, seed=12)
        protocol = Election(node, ['sender', 'absent'], 7, 'hybrid', Config(), [])
        # No sender protocol or global priority table is available to this receiver.
        # Misleading name cannot replace measurement of the incoming state.
        for index in range(8):
            bit = (173 >> index) & 1
            photon = Photon('priority_is_0', timeline,
                            quantum_state=(0j, 1+0j) if bit else (1+0j, 0j))
            photon.slot = index
            node.receive_qubit('sender', photon)
        self.assertEqual(protocol.proposals['sender'], 173)
        self.assertIsNone(protocol.leader)


if __name__ == '__main__':
    unittest.main()
