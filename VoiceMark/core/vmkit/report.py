import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
import numpy as np
from .common import read_jsonl, dump, digest


def cluster_interval(rows, metric, seed=2025):
    groups = defaultdict(list)
    for row in rows:
        if metric in row:
            groups[row.get("speaker", row["id"])].append(float(row[metric]))
    if not groups:
        return None
    blocks = list(groups.values())
    mean = float(np.mean([v for block in blocks for v in block]))
    if len(blocks) < 2:
        return {"mean": mean, "ci95": None, "speakers": len(blocks)}
    rng = np.random.default_rng(seed)
    estimates = [np.mean([v for i in rng.integers(0, len(blocks), len(blocks)) for v in blocks[i]]) for _ in range(2000)]
    return {"mean": mean, "ci95": np.quantile(estimates, [.025, .975]).tolist(), "speakers": len(blocks)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    a = p.parse_args()
    root = Path(a.run).resolve()
    rows = read_jsonl(root / "results.jsonl")
    marker = root / ("decode_completion.json" if (root / "clones.jsonl").exists() else "completion.json")
    complete = marker.exists() and json.loads(marker.read_text()).get("results_sha256") == digest(root / "results.jsonl")
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["condition"]].append(row)
    stats = {}
    for condition, subset in sorted(grouped.items()):
        stats[condition] = {"n": len(subset), "positive": subset[0]["positive"]}
        for metric in ["bit_acc", "message_exact", "far_expected", "far_optimistic", "far_pessimistic", "candidate_tie", "presence_at_001", "presence_score"]:
            summary = cluster_interval(subset, metric)
            if summary is not None:
                stats[condition][metric] = summary
        for metric in ["si_snr_db", "pesq", "stoi"]:
            qrows = [{**r, **r.get("quality", {})} for r in subset]
            summary = cluster_interval(qrows, metric)
            if summary is not None:
                stats[condition][metric] = summary
    dump(root / "summary.json", {"complete": complete, "conditions": stats,
         "ci_method": "2000 speaker-cluster bootstrap replicates, utterance-weighted mean; demo speaker identity unknown",
         "paper_equivalent": False})
    fields = ["condition", "n", "positive", "bit_acc", "message_exact", "far_expected", "far_optimistic", "far_pessimistic", "presence_at_001", "si_snr_db", "pesq", "stoi"]
    with (root / "summary.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for condition, st in stats.items():
            writer.writerow({key: condition if key == "condition" else st.get(key, {}).get("mean") if isinstance(st.get(key), dict) else st.get(key) for key in fields})
    def fmt(st, key):
        if key not in st:
            return "—"
        s = st[key]
        return f"{s['mean']:.4f}" + (f" [{s['ci95'][0]:.4f}, {s['ci95'][1]:.4f}]" if s["ci95"] else "")
    lines = ["# A021 VoiceMark 实测报告", "", f"运行完整性：{'已完成' if complete else '不完整，请勿作为最终结果'}。本报告仅汇总本目录真实结果。", "",
             "| 条件 | N | ACC（逐比特）及95%区间 | 整串完全正确 | FAR（并列随机期望） |", "|---|---:|---:|---:|---:|"]
    for condition, st in stats.items():
        lines.append(f"| {condition} | {st['n']} | {fmt(st, 'bit_acc')} | {fmt(st, 'message_exact')} | {fmt(st, 'far_expected')} |")
    lines += ["", "## 对照与音质", "", "| 条件 | presence ≥ 0.01 比例 | SI-SNR dB | PESQ | STOI |", "|---|---:|---:|---:|---:|"]
    for condition, st in stats.items():
        lines.append(f"| {condition} | {fmt(st, 'presence_at_001')} | {fmt(st, 'si_snr_db')} | {fmt(st, 'pesq')} | {fmt(st, 'stoi')} |")
    lines += ["", "## 解释边界", "",
              "- 置信区间按说话人聚类 bootstrap；官方演示音频的说话人身份未知，其区间仅供诊断。小样本不代表论文测试集。",
              "- ACC 是比特准确率；整串准确率单独报告。候选 FAR 使用 1 个真值和 99 个唯一随机候选。论文未说明并列处理，summary.csv 同时提供乐观与悲观界限。",
              "- 原始音频、codec 重建及干净提示克隆没有嵌入水印，因此不计算其 ACC/FAR。presence 阈值 0.01 源自演示页，没有独立校准；负样本上的该比例只是这个阈值下的误报率。",
              "- 有水印条件的 ACC/FAR 不因低 presence 分数而过滤。克隆后的内容不同，不将其与提示音频计算 PESQ/STOI/SI-SNR。",
              "- 本协议不是论文原表复现：数据划分、失真参数、候选策略与 F5 版本均存在明示差异。训练、消融、其他水印基线、CosyVoice、MaskGCT、SMOS 未包含。",
              "- 查阅 protocol.json、environment.json、results.jsonl 可追溯参数、依赖、逐条预测和文件哈希。", ""]
    (root / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(root / "REPORT.md")


if __name__ == "__main__":
    main()
