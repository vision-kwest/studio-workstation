import contextlib
import io
import sys
import unittest
from unittest import mock

from scripts import check_workstation_aws, workstation_lifecycle
from workstation.cli import describe

class TestDescribe(unittest.TestCase):
    def test_single_instance(self):
        class EC2:
            def describe_instances(self, **kwargs):
                return {'Reservations': [{'Instances': [{'InstanceId': 'i-123', 'State': {'Name': 'stopped'}}]}]}
        self.assertEqual(describe(EC2(), 'i-123')['InstanceId'], 'i-123')

    def test_missing_instance(self):
        class EC2:
            def describe_instances(self, **kwargs):
                return {'Reservations': []}
        with self.assertRaises(RuntimeError):
            describe(EC2(), 'i-123')


class TestExplicitWorkstationTarget(unittest.TestCase):
    def test_missing_stack_fails_before_aws(self):
        cases = [(check_workstation_aws, [])] + [
            (workstation_lifecycle, [action]) for action in ('status', 'stop', 'start')
        ] + [
            (workstation_lifecycle, [action, '--confirm-instance', 'i-0123456789abcdef0'])
            for action in ('stop', 'start')
        ]
        for helper, arguments in cases:
            with self.subTest(helper=helper.__name__, arguments=arguments), \
                 mock.patch.object(sys, 'argv', [helper.__name__, *arguments]), \
                 mock.patch.object(helper, 'aws') as aws, \
                 mock.patch.object(helper.subprocess, 'check_call') as wait, \
                 contextlib.redirect_stderr(io.StringIO()) as stderr:
                with self.assertRaises(SystemExit) as error:
                    helper.main()
                self.assertEqual(error.exception.code, 2)
                self.assertIn('--stack', stderr.getvalue())
                aws.assert_not_called()
                wait.assert_not_called()


if __name__ == '__main__': unittest.main()
