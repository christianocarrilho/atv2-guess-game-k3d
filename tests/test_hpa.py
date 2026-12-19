"""Respostas do HPA durante a primeira coleta de métricas."""
import json
import unittest
from unittest.mock import patch

import executar


class HpaTest(unittest.TestCase):
    @patch("executar.run")
    def test_aguarda_primeira_coleta(self, run):
        deployment = json.dumps({"spec": {"replicas": 2}, "status": {"readyReplicas": 2}})
        cpu = [{"resource": {"name": "cpu", "current": {"averageUtilization": 0}}}]
        active = [{"type": "ScalingActive", "status": "True"}]
        statuses = [
            {},
            {"currentMetrics": None, "conditions": active},
            {"currentMetrics": cpu, "conditions": None},
            {"currentMetrics": [], "conditions": []},
            {"currentMetrics": cpu, "conditions": active},
        ]
        run.side_effect = [
            response for status in statuses
            for response in (json.dumps({"status": status}), deployment)
        ]
        result = executar.wait("HPA", lambda: executar.state(["kubectl"]), interval=0)
        self.assertEqual(result, (2, 2))
        self.assertEqual(run.call_count, 2 * len(statuses))
