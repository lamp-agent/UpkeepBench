"""Local collection identity, restart and malformed reply tests with no network."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from upkeepbench.upgrade import collect
from upkeepbench.upgrade.protocol import panel


class LocalAdapterTests(unittest.TestCase):
    @patch.object(collect, "HTTPConnection")
    def test_loopback_only_and_pinned_identity(self, connect):
        with TemporaryDirectory() as root:
            weights = Path(root, "weights")
            weights.write_bytes(b"example")
            props = dict(model_path=str(weights.resolve()), model_alias="local-qwen",
                         default_generation_settings={"n_ctx": 8192}, total_slots=1,
                         build_info="test")
            response = connect.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(props)
            identity = collect.identity(17001, weights)
            self.assertEqual(connect.call_args.args, ("127.0.0.1", 17001))
            self.assertEqual(identity["weights_sha256"], sha256(b"example").hexdigest())
            for bad in ({"model_path": "other"}, {"model_alias": "unknown"},
                        {"default_generation_settings": {"n_ctx": 1024}}, {"total_slots": 2}):
                response.read.return_value = json.dumps({**props, **bad})
                with self.assertRaises(ValueError):
                    collect.identity(17001, weights)

    @patch.object(collect, "query")
    @patch.object(collect, "identity")
    def test_resumes_only_with_same_identity_and_keeps_invalid_answer(self, identity, query):
        with TemporaryDirectory() as root:
            path = Path(root, "run.json")
            jobs = panel()[:2]
            first = jobs[0].record("bad", "length")
            second = jobs[1].control("hold")
            query.side_effect = [first, RuntimeError("offline"), second]
            identity.return_value = {"weights_sha256": "a"}
            with self.assertRaises(RuntimeError):
                collect.collect(jobs, 1, path, Path(root))
            self.assertFalse(path.exists())
            identity.return_value = {"weights_sha256": "b"}
            with self.assertRaises(ValueError):
                collect.collect(jobs, 1, path, Path(root))
            identity.return_value = {"weights_sha256": "a"}
            collect.collect(jobs, 1, path, Path(root))
            self.assertEqual(json.loads(path.read_bytes()), [first, second])
            self.assertEqual(query.call_count, 3)
            with self.assertRaises(FileExistsError):
                collect.collect(jobs, 1, path, Path(root))
