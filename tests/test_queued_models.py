"""Queue intake configuration and receipts contain no transport configuration."""
import unittest
from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from unittest.mock import Mock

from services.alerting.admission import AdmissionPolicy
from services.alerting.outbox import RetryPolicy
from services.alerting.queued import QueueConfiguration, QueueDestination, QueueNotificationResult, QueueReceipt, QueuedNotificationManager


class TestQueuedModels(unittest.TestCase):
    def configuration(self, **changes):
        return QueueConfiguration(**(dict(destinations=(QueueDestination('telegram-v1', 'telegram'),), admission_policy=AdmissionPolicy(presence_cooldown_seconds=600)) | changes))

    def test_queue_configuration_freezes_destinations_and_requires_explicit_valid_policies(self):
        destinations = [QueueDestination('telegram-v1', 'telegram')]
        value = self.configuration(destinations=destinations); destinations.clear()
        self.assertEqual(len(value.destinations), 1)
        with self.assertRaises(FrozenInstanceError):value.destinations = ()
        for changes in ({'destinations': []}, {'destinations': ['invalid']}, {'destinations': [value.destinations[0]] * 2},
                        {'destinations': [QueueDestination('label-' + str(i), 'telegram') for i in range(11)]},
                        {'admission_policy': None}, {'retry_policy': None}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):self.configuration(**changes)
        for label, provider in (('https://private-token', 'telegram'), ('safe-v1', 'https://private-token')):
            with self.assertRaises(ValueError):QueueDestination(label, provider)

    def test_queue_receipts_distinguish_admission_from_delivery_and_validate_reasons(self):
        identity = 'outbox:v1:' + 'a' * 64
        values = dict(destination='telegram-v1', provider='telegram', status='accepted', job_id=identity)
        for changes in ({}, {'status': 'existing'}, {'status': 'rejected', 'reason': 'group-rate'},
                        {'status': 'unavailable', 'job_id': None, 'reason': 'admission-unavailable'}):
            self.assertEqual(QueueReceipt(**(values | changes)).to_dict()['status'], (values | changes)['status'])
        for changes in ({'status': 'sent'}, {'reason': 'secret-response'}, {'status': 'rejected'},
                        {'job_id': 'invalid'}, {'status': 'unavailable', 'reason': 'admission-unavailable'},
                        {'status': 'unavailable', 'job_id': None, 'reason': 'raw-diagnostic'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):QueueReceipt(**(values | changes))

    def test_queue_receipt_batch_is_immutable_bounded_metadata_with_explicit_zero_provider_calls(self):
        receipt = QueueReceipt('telegram-v1', 'telegram', 'unavailable', None, 'clock-unavailable')
        values = [receipt]; result = QueueNotificationResult(values); values.clear()
        self.assertEqual(result.to_dict(), {'mode': 'queue-only', 'provider_calls': 0, 'receipts': [receipt.to_dict()]})
        with self.assertRaises(FrozenInstanceError):result.receipts = ()
        for invalid in ([], [receipt] * 2, ['invalid']):
            with self.assertRaises(ValueError):QueueNotificationResult(invalid)

    def test_queue_manager_validates_collaborators_and_policy_before_using_storage(self):
        config = self.configuration(); repository = SimpleNamespace(admission_policy=config.admission_policy, admit=Mock())
        for changes in ({'network_scope': ''}, {'configuration': None}, {'clock': 1}, {'repository': None}):
            arguments = dict(repository=repository, network_scope='lab', configuration=config) | changes
            with self.subTest(changes=changes), self.assertRaises(ValueError):QueuedNotificationManager(**arguments)
        mismatch = SimpleNamespace(admission_policy=AdmissionPolicy(), admit=Mock())
        with self.assertRaises(ValueError):QueuedNotificationManager(mismatch, network_scope='lab', configuration=config)
        manager = QueuedNotificationManager(repository, network_scope='lab', configuration=config)
        with self.assertRaises(ValueError):manager.notify(None)
        repository.admit.assert_not_called()
