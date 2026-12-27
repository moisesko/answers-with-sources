"""Tests the page without AWS: a stand-in answers for the model and for the counter."""
import base64
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import handler

HOTEL = {"found": True, "answer": "The hotel limit is EUR 180 per night.", "quotes": [{"section": "EXP-2026/1", "quote": "The limit is EUR 180 per night."}]}


def post(question, reader="staff", encoded=False):
    body = urlencode({"q": question, "r": reader})
    return {"requestContext": {"http": {"method": "POST"}}, "isBase64Encoded": encoded, "body": base64.b64encode(body.encode()).decode() if encoded else body}


class Page(unittest.TestCase):
    def setUp(self):
        self.prompts = []
        self.reply = json.dumps(HOTEL)

    def chat(self, prompt):
        self.prompts.append(prompt)
        return "hotel limit night" if len(self.prompts) == 1 else self.reply

    def run_page(self, event, room=True, day="2027-01-30"):
        return handler.main(event, chat=self.chat, count=lambda _: room, day=day)

    def test_opening_the_page_costs_nothing(self):
        answer = self.run_page({"requestContext": {"http": {"method": "GET"}}})
        self.assertEqual((answer["statusCode"], self.prompts), (200, []))
        for slot in ("CODE", "QUESTION", "RESULT", "STAFF", "PARTNER", "EXAMPLES"):
            self.assertNotIn(slot, answer["body"])

    def test_an_address_with_a_key_in_it_never_reaches_the_page(self):
        opening = {"requestContext": {"http": {"method": "GET"}}}
        for address, shown in (("https://example.test/code", True), ("https://name:key@example.test/code", False), ("https://key@example.test/code", False),
                               ("https://example.test/code?token=key", False), ("javascript:alert(1)", False), ("", False)):
            with patch.object(handler, "CODE_URL", address):
                self.assertEqual("Code and test results" in self.run_page(opening)["body"], shown, address)

    def test_the_answer_comes_with_its_source(self):
        for encoded in (False, True):
            self.prompts = []
            body = self.run_page(post("What is the most I can pay for a hotel?", encoded=encoded))["body"]
            self.assertIn("EUR 180 per night", body)
            self.assertIn("EXP-2026/1", body)

    def test_a_number_that_is_not_in_the_document_does_not_go_out(self):
        self.reply = json.dumps({**HOTEL, "answer": "The hotel limit is EUR 500 per night."})
        self.assertNotIn("500", self.run_page(post("What is the most I can pay for a hotel?"))["body"])

    def test_the_visitor_cannot_put_code_on_the_page(self):
        body = self.run_page(post('</textarea><script>alert(1)</script> RESULT "'))["body"]
        self.assertNotIn("<script", body)
        self.assertEqual(body.count("<form"), 1)

    def test_a_full_day_or_the_end_date_never_calls_the_model(self):
        self.assertEqual(self.run_page(post("Hotel limit?"), room=False)["statusCode"], 429)
        self.assertIn("has ended", self.run_page(post("Hotel limit?"), day="2027-06-21")["body"])
        self.assertEqual(self.prompts, [])

    def test_an_empty_question_is_refused_and_a_long_one_is_cut(self):
        self.assertEqual(self.run_page(post("   "))["statusCode"], 400)
        self.assertEqual(self.prompts, [])
        self.run_page(post("a" * 5000))
        self.assertNotIn("a" * 301, self.prompts[0])

    def test_only_the_partner_reads_the_partner_documents(self):
        self.run_page(post("How is the profit shared?", "boss"))
        self.assertNotIn("[FEE-", self.prompts[1])
        self.prompts = []
        self.run_page(post("How is the profit shared?", "partner"))
        self.assertIn("[FEE-", self.prompts[1])

    def test_when_the_model_is_down_the_person_still_gets_a_reply(self):
        def down(_):
            raise OSError("ThrottlingException")
        body = handler.main(post("Hotel limit?"), chat=down, count=lambda _: True, day="2027-01-30")["body"]
        self.assertIn("not working right now", body)


if __name__ == "__main__":
    unittest.main()
