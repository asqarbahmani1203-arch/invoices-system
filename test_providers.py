import json, unittest
from unittest.mock import patch
import core as c
import providers as p


class ProviderTests(unittest.TestCase):
    @patch("requests.Session.post")
    def test_routes(self, post):
        raw = json.dumps(c.SAMPLE)
        r = post.return_value
        r.status_code = 200
        for name in p.SERVICES:
            with self.subTest(name=name):
                url = "https://example.org/v1/chat/completions"
                if name == "Gemini":
                    response = {
                        "candidates": [
                            {
                                "finishReason": "STOP",
                                "content": {"parts": [{"text": raw}]},
                            }
                        ]
                    }
                elif name == "Claude":
                    response = {
                        "stop_reason": "end_turn",
                        "content": [{"type": "text", "text": raw}],
                    }
                else:
                    response = {
                        "choices": [
                            {"finish_reason": "stop", "message": {"content": raw}}
                        ]
                    }
                r.json.return_value = response
                key = "" if name in p.LOCAL else "test-key"
                self.assertEqual(
                    c.extract(b"image", key, "vision", name, url), c.SAMPLE
                )
                args, kwargs = post.call_args
                self.assertTrue(args[0].startswith(p.SERVICES[name][0] or url))
                self.assertFalse(kwargs["allow_redirects"])
                self.assertNotIn("test-key", str(kwargs["json"]))
                if name in p.LOCAL:
                    self.assertFalse(kwargs["headers"])
                if name == "Gemini":
                    self.assertEqual(kwargs["headers"], {"x-goog-api-key": key})

    @patch("requests.Session.post")
    def test_errors(self, post):
        for name in ("Custom", "Gemini"):
            with self.assertRaises(p.AIError):
                c.extract(b"x", "key", "../bad", name, "http://unsafe")
        post.assert_not_called()
        r = post.return_value
        r.status_code = 200
        r.json.return_value = {
            "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]
        }
        with self.assertRaises(p.AIError):
            c.extract(b"x", "k", "model")
        r.status_code = 429
        with self.assertRaisesRegex(p.AIError, "429"):
            c.extract(b"x", "k", "model")
