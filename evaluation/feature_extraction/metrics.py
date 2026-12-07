"""Feature accuracy plus explicitly defined label-based F1, without inference."""
from collections import defaultdict
import json
from .shared.common import metrics


def summarize(records):
    groups = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    skipped = 0
    for row in records:
        for check in row['checks']:
            if isinstance(check['expected'], dict):
                skipped += 1
                continue  # Percentage compositions use exact-match accuracy, not label F1.
            def labels(value):
                if value is None:
                    return set()
                if isinstance(value, dict):
                    return {json.dumps(value, sort_keys=True)}
                return set(value) if isinstance(value, list) else {value}
            expected, predicted = labels(check['expected']), labels(check['predicted'])
            for label in expected | predicted:
                counts = groups[check['feature']][label]
                counts[0] += label in expected & predicted
                counts[1] += label in predicted - expected
                counts[2] += label in expected - predicted
    macro, weighted = [], []
    tp = fp = fn = 0
    per_feature = {}
    for feature, counts in sorted(groups.items()):
        supported, weighted_sum, support = [], 0, 0
        for t, f, n in counts.values():
            tp += t; fp += f; fn += n
            f1 = 2*t / (2*t+f+n) if 2*t+f+n else 0
            if t+n:
                supported.append(f1)
                weighted_sum += (t+n)*f1
                support += t+n
        if support:
            m, w = sum(supported)/len(supported), weighted_sum/support
            macro.append(m); weighted.append(w)
            per_feature[feature] = dict(macro_f1=m, weighted_f1=w, support=support)
    return dict(metrics=metrics(records), f1=dict(
        macro_f1=sum(macro)/len(macro) if macro else None,
        weighted_f1=sum(weighted)/len(weighted) if weighted else None,
        label_micro_f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
        label_micro_precision=tp/(tp+fp) if tp+fp else None,
        label_micro_recall=tp/(tp+fn) if tp+fn else None,
        tp=tp, fp=fp, fn=fn, per_feature=per_feature,
        composition_checks_excluded=skipped,
        definition='Macro: mean per-feature macro-F1 over ground-truth-supported labels. '
                   'Weighted: mean per-feature support-weighted F1. Lists split into labels. '
                   'outside_schema is a false predicted label; missing values add only FN. '
                   'Percentage compositions scored only by exact-match accuracy.'))
