"""Reproducible CSV experiments; run as a module from the repository root."""
import argparse
import csv
from pathlib import Path
import random
from statistics import mean

from .modelo import Config, run


def write_csv(path, rows):
    if not rows:
        return
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sizes', nargs='+', type=int, default=[3, 5, 7, 10])
    parser.add_argument('--repetitions', type=int, default=10)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--attenuation', type=float, default=0)
    parser.add_argument('--bits', type=int, default=8)
    parser.add_argument('--distance', type=float, default=1000)
    parser.add_argument('--classical-delay', type=int, default=5_000_000)
    parser.add_argument('--frequency', type=float, default=80_000_000)
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parents[1] / 'resultados')
    args = parser.parse_args()
    if args.repetitions < 1 or any(n < 1 or n > min(100, 2**args.bits) for n in args.sizes):
        parser.error('Use positive repetitions and sizes within 1..min(100, 2**bits)')
    root = Path(__file__).resolve().parents[1] / 'resultados'
    output = args.output.resolve()
    if not output.is_relative_to(root):
        parser.error('La salida debe estar en resultados de la versión 2')
    config = Config(attenuation_db_m=args.attenuation, priority_bits=args.bits,
                    distance_m=args.distance, classical_delay_ps=args.classical_delay,
                    frequency_hz=args.frequency)
    config.validate()
    scenario = 'ideal' if args.attenuation == 0 else 'attenuation'
    output = output / scenario
    output.mkdir(parents=True, exist_ok=True)
    all_metrics = []
    for mode in ('classical', 'hybrid'):
        rows, events = [], []
        for size in args.sizes:
            for repetition in range(args.repetitions):
                seed = args.seed + repetition
                priorities = list(range(1, size+1)) if size < 2**args.bits else list(range(size))
                random.Random(seed).shuffle(priorities)
                metrics, journal = run(priorities, mode, seed, config)
                metrics['repetition'] = repetition
                rows.append(metrics)
                events.extend(dict(nodes=size, repetition=repetition, **e) for e in journal)
        write_csv(output / f'{mode}.csv', rows)
        write_csv(output / f'{mode}_events.csv', events)
        all_metrics.extend(rows)
    summary = []
    for size in args.sizes:
        for mode in ('classical', 'hybrid'):
            rows = [r for r in all_metrics if r['nodes'] == size and r['mode'] == mode]
            latencies = [r['latency_ps'] for r in rows if r['completed']]
            summary.append(dict(nodes=size, mode=mode, scenario=scenario, runs=len(rows),
                                successes=sum(r['completed'] for r in rows),
                                mean_latency_successes_ps=mean(latencies) if latencies else None,
                                mean_classical_sent=mean(r['classical_sent'] for r in rows),
                                mean_photons_sent=mean(r['photons_sent'] for r in rows)))
    write_csv(output / 'summary.csv', summary)
    for row in summary:
        print(row)


if __name__ == '__main__':
    main()
