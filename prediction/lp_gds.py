import argparse
import getpass
import os
import json
import time
from pathlib import Path

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from graphdatascience import GraphDataScience


def save_json(path, obj):
    if isinstance(obj, pd.Series):
        obj = obj.to_dict()
    path.write_text(json.dumps(obj, indent=2, default=str), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--start-seed', type=int, default=42)
    parser.add_argument('--output', default='lp_results')
    parser.add_argument('--uri', default='bolt://localhost:7687')
    parser.add_argument('--user', default='neo4j')
    parser.add_argument('--database', default='neo4j')
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    raw = out / 'raw'
    raw.mkdir(exist_ok=True)
    gds = GraphDataScience(args.uri, auth=(args.user, os.environ.get('NEO4J_PASSWORD') or getpass.getpass('Neo4j password: ')))
    if args.database != "neo4j":
        gds.set_database(args.database)
    models = ('LogisticRegression', 'MultilayerPerceptron', 'RandomForest')
    rows = []
    for seed in range(args.start_seed, args.start_seed + args.repeats):
        for i, name in enumerate(models):
            tag = f'lp_revision_{seed}_{i}'
            G = pipe = model = None
            start = time.monotonic()
            print(f'Seed {seed}: {name}', flush=True)
            try:
                G, project_result = gds.graph.project(
                    tag + '_graph', 'Lecturer',
                    {'CO_AUTHORED': {'orientation': 'UNDIRECTED', 'properties': ['N_ITEM']}})
                save_json(raw / (tag + '_projection.json'), project_result)
                pipe = gds.lp_pipe(tag + '_pipe')
                pipe.addNodeProperty('fastRP', embeddingDimension=256,
                                     mutateProperty='embedding', randomSeed=42)
                pipe.addFeature('hadamard', nodeProperties=['embedding'])
                pipe.configureSplit(trainFraction=0.6, testFraction=0.25, validationFolds=3, negativeSamplingRatio=1.0)
                if i == 0:
                    pipe.addLogisticRegression(maxEpochs=500, penalty=(1e-4, 1e2))
                elif i == 1:
                    pipe.addMLP(hiddenLayerSizes=[4, 2], penalty=0.5, patience=2,
                                classWeights=[0.55, 0.45], focusWeight=(0.0, 0.1))
                else:
                    pipe.addRandomForest(maxDepth=(2, 10))
                model, result = pipe.train(G, modelName=tag + '_model',
                                           targetRelationshipType='CO_AUTHORED', randomSeed=seed)
                save_json(raw / (tag + '_train.json'), result)
                metrics = result['modelInfo']['metrics']['AUCPR']
                save_json(raw / (tag + '_metrics.json'), model.metrics())
                row = {'seed': seed, 'model': name, 'test': metrics['test'],
                       'train': metrics['train']['avg'], 'validation': metrics['validation']['avg'],
                       'seconds': time.monotonic() - start}
                rows.append(row)
                pd.DataFrame(rows).to_csv(out / 'runs.csv', index=False)
                print(row, flush=True)
            finally:
                for obj in (model, pipe, G):
                    if obj is not None:
                        try:
                            obj.drop()
                        except Exception as exc:
                            print(f'Cleanup warning: {exc}', flush=True)
    df = pd.DataFrame(rows)
    summary = df.groupby('model')[['train', 'validation', 'test']].agg(['count', 'mean', 'std'])
    summary.columns = ['_'.join(c) for c in summary.columns]
    summary = summary.reindex(models)
    summary.to_csv(out / 'summary.csv')
    x = np.arange(len(models))
    width = 0.25
    fig, ax = plt.subplots(layout='constrained')
    for j, attribute in enumerate(('test', 'train', 'validation')):
        measurement = summary[attribute + '_mean'].round(3).to_numpy()
        rects = ax.bar(x + width * j * 1.1, measurement, width, label=attribute)
        ax.bar_label(rects, padding=6)
    ax.set_ylabel('AUCPR score')
    ax.set_xticks(x + width, models)
    ax.legend(loc='upper left')
    low = min(summary[c + '_mean'].min() for c in ('test', 'train', 'validation'))
    high = max(summary[c + '_mean'].max() for c in ('test', 'train', 'validation'))
    ax.set_ylim(min(0.86, low - 0.01), max(0.98, high + 0.015))
    fig.savefig(out / 'models.png', dpi=300, bbox_inches='tight')
    fig.savefig(out / 'models.pdf', bbox_inches='tight')
    plt.close(fig)
    print(summary.to_string())
    print(f'Results: {out.resolve()}')
    if args.repeats == 1:
        print('One run: standard deviations are undefined. Inspect raw JSON for sample counts.')


if __name__ == '__main__':
    main()
