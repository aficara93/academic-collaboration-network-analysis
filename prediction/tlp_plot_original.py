import argparse
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

parser = argparse.ArgumentParser(description='Regenerate mean ROC curves in the original plotting style.')
parser.add_argument('folder', nargs='?', default='.', help='Folder containing ROC curve CSVs and summary.csv')
args = parser.parse_args()
folder = Path(args.folder)
summary = pd.read_csv(folder / 'summary.csv')
out = folder / 'figures_original_style'
out.mkdir(exist_ok=True)
plt.rcdefaults()
labels = [('JC', 'Jaccard Coefficient'), ('AA', 'Adamic Adar'), ('PA', 'Preferential Attachment'), ('CN', 'Common Neighbors')]
for percent in (20, 50, 70, 90):
    path = folder / f'roc_{percent}_curve.csv'
    if not path.exists():
        print(f'Skipping missing file: {path}')
        continue
    curves = pd.read_csv(path)
    plt.figure()
    for key, name in labels:
        curve = curves[curves.algorithm == key].sort_values('x')
        auc = summary.loc[(summary.removal.sub(percent / 100).abs() < 1e-9) & (summary.algorithm == key), 'AUROC_mean'].item()
        plt.plot(curve.x, curve['mean'], label=name + ' - AUC ' + str(round(auc, 2)))
    plt.xlabel('False Positive Rate')
    plt.ylabel('True Positive Rate')
    plt.title(f'Percentage of removed edges: {percent}%')
    plt.legend()
    plt.savefig(out / f'roc_{percent}.png', dpi=300, bbox_inches='tight')
    plt.savefig(out / f'roc_{percent}.pdf', bbox_inches='tight')
    plt.close()
    print(f'Saved ROC {percent}%')
