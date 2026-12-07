"""Run repository unittest suites offline and write machine-readable results."""
import argparse
import contextlib
from datetime import datetime, timezone
import io
import hashlib
import os
import json
from pathlib import Path
import socket
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
PRODUCTION = ['query_parsing/tests', 'dataset_preparation/tests', 'image_processing/tests',
              'feature_extraction/tests', 'ranking/tests', 'search_ui/tests']
TOOLING = ['experiments/query_parsing/tests', 'evaluation/feature_extraction/tests', 'experiments/ranking',
           'evaluation/ranking']
# Tests may start a local server on the loopback interface; every other host is refused.
LOCAL_HOSTS = {'127.0.0.1', 'localhost', '::1'}


def offline(original, host):
    def call(*args, **kwargs):
        if host(*args) not in LOCAL_HOSTS:
            raise AssertionError('Network forbidden in offline tests')
        return original(*args, **kwargs)
    return call


class Tee(io.TextIOBase):
    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for stream in self.streams:
            stream.write(text)
        return len(text)

    def flush(self):
        for stream in self.streams:
            stream.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=['all', 'production', 'tooling'], default='all')
    parser.add_argument('--report-dir', type=Path, default=ROOT/'test_reports')
    args = parser.parse_args()
    folders = (PRODUCTION if args.suite != 'tooling' else []) + (TOOLING if args.suite != 'production' else [])
    modules = [str(p.relative_to(ROOT).with_suffix('')).replace('/', '.')
               for folder in folders for p in sorted((ROOT/folder).glob('test_*.py'))]
    if not modules:
        parser.error('No tests found')
    args.report_dir = args.report_dir.resolve()
    os.chdir(ROOT)  # Existing suites also use repository-relative fixture paths.
    args.report_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    # Deliberately disallow real remote services, credential refresh and downloads.
    # Tests may still replace these functions with their own explicit mocks.
    with (args.report_dir/'unittest.log').open('w', encoding='utf-8') as log:
        with contextlib.ExitStack() as stack:
            for name, original, host in (
                    ('socket.socket.connect', socket.socket.connect, lambda _, address, *rest: address[0]),
                    ('socket.create_connection', socket.create_connection, lambda address, *rest: address[0]),
                    ('socket.getaddrinfo', socket.getaddrinfo, lambda host, *rest: host)):
                stack.enter_context(patch(name, new=offline(original, host)))
            stack.enter_context(contextlib.redirect_stdout(Tee(sys.stdout, log)))
            suites = [(name, unittest.defaultTestLoader.loadTestsFromName(name)) for name in modules]
            counts = {name: suite.countTestCases() for name, suite in suites}
            suite = unittest.TestSuite(suite for _, suite in suites)
            result = unittest.TextTestRunner(stream=Tee(sys.stderr, log), verbosity=2).run(suite)
    report = dict(timestamp_utc=datetime.now(timezone.utc).isoformat(), suite=args.suite,
        test_modules=modules, tests_per_module=counts,
        test_source_sha256={name: hashlib.sha256((ROOT / (name.replace('.', '/')+'.py')).read_bytes()).hexdigest()
                            for name in modules}, tests_run=result.testsRun, successful=result.wasSuccessful(),
        seconds=round(time.monotonic()-started, 3), network_allowed=False,
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        skipped=[dict(test=str(test), reason=reason) for test, reason in result.skipped],
        expected_failures=[dict(test=str(test), traceback=trace) for test, trace in result.expectedFailures],
        unexpected_successes=[str(test) for test in result.unexpectedSuccesses])
    (args.report_dir/'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(f'Report: {args.report_dir / "summary.json"}')
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
