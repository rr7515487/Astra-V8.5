"""Astra V8.5 离线验收。默认运行 1063 项及 M3.3–M3.7 专项，--special 仅运行专项。"""
from collections import Counter
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys
import tempfile

CORE = Path(__file__).resolve().parents[1]
DEV = CORE.parent / "05_开发与测试"
BASE = DEV / "综合验收85"
OUT = DEV / "audit85/第五阶段/O7_1222"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--special", action="store_true")
    mode.add_argument("--ui6-only", action="store_true")
    mode.add_argument("--ui7-only", action="store_true")
    args = parser.parse_args()
    expected = json.loads((BASE / "baseline.json").read_text("utf8"))
    jobs = {"original": (CORE / "离线验证/界面检查.py", 888)}
    jobs.update({f"o{i}": (BASE / f"O{i}_1222/test_o{i}.py", n)
                 for i, n in enumerate([9, 9, 10, 18, 26], 2)})
    if args.ui6_only:
        jobs.clear()
    if not args.special:
        jobs["ui6"] = (CORE / "离线验证/界面回归85.py", 9)
        expected["ui6"] = [f"test_{case} (ui6.P2)" for case in
                           ("body", "split", "hidden", "focus", "dpi", "bounds")]
        expected["ui6"].extend(f"test_{case} (ui6.P3)" for case in
                              ("restore", "monitors", "visual"))
    if args.ui7_only:
        jobs.clear()
    if not args.special and not args.ui6_only:
        jobs["ui7"] = (CORE / "离线验证/界面验收七.py", 9)
        expected["ui7"] = [f"test_{case} (__main__.UI7)" for case in
                           ('theme', 'navigation', 'overview', 'settings', 'dialogs', 'legacy', 'dpi125', 'dpi150', 'dpi200')]
    if not (args.ui6_only or args.ui7_only):
        cases = ['test_stale', 'test_merge', 'test_delete', 'test_rename', 'test_delete_changed', 'test_collision', 'test_scalar', 'test_missing', 'test_elapsed', 'test_failure', 'test_replace', 'test_foreign', 'test_future', 'test_legacy', 'test_ambiguous', 'test_busy', 'test_context', 'test_rename_race', 'test_extension_delete', 'test_broken', 'test_window', 'test_process_merge', 'test_process_conflict']
        jobs["r1"] = (CORE / "离线验证/配置验收R1.py", len(cases))
        expected["r1"] = [f"{case} (__main__.R1)" for case in cases]
        r2 = ['test_identity', 'test_snapshot', 'test_workers', 'test_nested', 'test_bounds', 'test_release', 'test_owner', 'test_gap', 'test_channel', 'test_disable']
        jobs["r2"] = (CORE / "离线验证/追踪验收R2.py", len(r2))
        expected["r2"] = [f"{case} (__main__.R2)" for case in r2]
        r21 = ['test_tag', 'test_partial', 'test_negative', 'test_body', 'test_recover', 'test_order', 'test_error', 'test_busy', 'test_cutoff', 'test_incomplete', 'test_final_age', 'test_peaks', 'test_duplicate']
        jobs["r21"] = (CORE / "离线验证/定位验收R21.py", len(r21))
        expected["r21"] = [f"{case} (__main__.R21)" for case in r21]
        r3 = ['test_lock', 'test_remaining', 'test_gpu_late', 'test_cpu_late', 'test_build_busy', 'test_invalid_provider', 'test_failed_build', 'test_consecutive', 'test_cancel', 'test_old_link', 'test_epoch', 'test_sweep', 'test_drain', 'test_log_failure', 'test_close_error', 'test_clock']
        jobs["r3"] = (CORE / "离线验证/退出验收R3.py", len(r3))
        expected["r3"] = [f"{case} (__main__.R3)" for case in r3]
        mobile = ['test_status', 'test_exp', 'test_epoch', 'test_run', 'test_exp_owner', 'test_busy', 'test_idle', 'test_closed', 'test_age', 'test_http', 'test_process']
        jobs["mobile"] = (CORE / "离线验证/移动验收85.py", len(mobile))
        expected["mobile"] = [f"{case} (__main__.Mobile)" for case in mobile]
        m32 = ['test_preview', 'test_mismatch', 'test_unknown', 'test_old_source', 'test_old_session', 'test_vitals', 'test_cached', 'test_age', 'test_location', 'test_gateway', 'test_idle', 'test_switch']
        jobs["m32"] = (CORE / "离线验证/移动验收M32.py", len(m32))
        expected["m32"] = [f"{case} (__main__.M32)" for case in m32]
        m37 = ['devices','legacy','restart','paired_http','quality','age','xp','map_frame','web']
        jobs['m37'] = (CORE / '离线验证/移动验收M37.py', len(m37))
        expected['m37'] = [f'test_{case} (__main__.Mobile37)' for case in m37]
    if args.special:
        del jobs["original"]
    OUT.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="run_", dir=OUT))
    print(run, flush=True)
    results = {}
    for name, (script, count) in jobs.items():
        original = name == "original"
        cmd = [sys.executable, "-B", "-X", "utf8", str(script)]
        if original:
            cmd.append("--all")
        if name in ("ui6", "ui7", "m37"):
            cmd.append(str(run))
        log = run / (name + ".log")
        with log.open("wb") as stream:
            try:
                code = subprocess.run(cmd, cwd=CORE, stdout=stream,
                                      stderr=subprocess.STDOUT).returncode
            except OSError as exc:
                stream.write(str(exc).encode())
                code = -1
        text = log.read_text("utf8", errors="replace")
        if original:
            files = re.findall(r"^.+review85_\w+\.txt$", text, re.M)
            ids = []
            for i, path in enumerate(files):
                if Path(path).is_file():
                    data = Path(path).read_text("utf8")
                    (run / f"group{i+1}.txt").write_text(data, "utf8")
                    ids.extend(c+"."+a for a, c in re.findall(
                        r"^(test\w*) \(([\w.]+)\)", data, re.M))
            clean = len(files) == 7 and re.findall(
                r"验收统计 执行=(\d+) 跳过=0 退出码=0", text
            ) == "44 290 166 173 160 9 46".split()
        else:
            ids = re.findall(r"^(test\w* \([\w.]+\)) \.\.\. ok", text, re.M)
            clean = "OK" in text.splitlines() and f"Ran {count} tests" in text
        want, got = Counter(expected[name]), Counter(ids)
        passed = code == 0 and clean and len(want) == count == len(ids) and want == got
        results[name] = dict(exit=code, passed=passed, clean=clean, count=len(ids),
                             missing=list((want-got).elements()),
                             extra=list((got-want).elements()), ids=sorted(ids))
        print(name, len(ids), passed, flush=True)
        (run / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), "utf8")
    ok = all(row["passed"] for row in results.values())
    print("PASS" if ok else "FAIL", sum(row["count"] for row in results.values()))
    return int(not ok)


if __name__ == "__main__":
    sys.exit(main())

