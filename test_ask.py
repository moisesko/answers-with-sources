"""Tests for the limits in the code. They use a scripted model, so they run in a second and need no AI."""
import json
import unittest

from ask import ask, load, problem, search, sections_for
from evaluate import check


def script(reply):
    """A fake model: the first call gives search words, the second one gives this reply."""
    prompts = []

    def chat(prompt):
        prompts.append(prompt)
        return "hotels limit night" if len(prompts) == 1 else reply if isinstance(reply, str) else json.dumps(reply)

    return chat, prompts


def reply(answer, section, quote):
    return {"found": True, "answer": answer, "quotes": [{"section": section, "quote": quote}]}


class Reading(unittest.TestCase):
    def test_a_replaced_version_is_never_shown(self):
        names = sections_for("partner", load())
        self.assertIn("IC-2026/1", names)
        self.assertNotIn("IC-2025/1", names)

    def test_only_partners_reach_the_profit_share(self):
        self.assertIn("FEE-2026/2", sections_for("partner", load()))
        self.assertNotIn("FEE-2026/2", sections_for("staff", load()))
        self.assertNotIn("FEE-2026/2", sections_for("anything else", load()))
        chat, prompts = script({"found": False, "answer": "", "quotes": []})
        ask("How is the profit shared after the 8% per year?", "staff", chat)
        self.assertNotIn("20% of the profit", "".join(prompts))  # the model did not see it, so it cannot tell

    def test_search_puts_the_rare_word_first(self):
        sections = {"A/1": "rent rent loan", "A/2": "rent badge", "A/3": "rent"}
        self.assertEqual(search("badge rent", sections)[0], "A/2")
        self.assertEqual(search("nothing here", sections), [])
        self.assertEqual(search("hotel", {"A/1": "Hotels cost more", "A/2": "Meals"}), ["A/1"])


class Answers(unittest.TestCase):
    QUOTE = "The limit is EUR 180 per night."

    def result(self, answer):
        return ask("What is the hotel limit?", "staff", script(answer)[0])

    def test_a_quoted_answer_goes_out_with_its_source(self):
        outcome = self.result(reply("Up to EUR 180 per night.", "EXP-2026/1", self.QUOTE))
        self.assertEqual((outcome["status"], outcome["sources"][0]["section"]), ("answered", "EXP-2026/1"))

    def test_these_answers_never_go_out(self):
        for answer in (
            reply("Up to EUR 300.", "EXP-2026/1", "The limit is EUR 300 per night."),  # invented quote
            reply("Up to EUR 300.", "EXP-2026/1", self.QUOTE),  # real quote, another number
            reply("Up to EUR 180.", "FEE-2026/1", self.QUOTE),  # section that was not shown
            reply("Up to EUR 180.", "EXP-2026/1", "EUR"),  # a quote too short to prove anything
            {"found": True, "answer": "Up to EUR 180.", "quotes": []},  # no quote
            "The limit is EUR 180.",  # not the agreed format
        ):
            outcome = self.result(answer)
            self.assertEqual(outcome["status"], "not confirmed", answer)
            self.assertNotIn("180", outcome["text"])
            self.assertNotIn("300", outcome["text"])

    def test_a_number_may_come_from_the_question(self):
        shown = {"BUY-2026/1": "Orders above EUR 10,000 need three written quotes."}
        good = reply("For 14,000 euros you need three quotes.", "BUY-2026/1", "Orders above EUR 10,000 need three written quotes.")
        self.assertIsNone(problem(good, shown, "I want to order furniture for 14,000 euros."))
        self.assertEqual(problem(good, shown, "I want to order furniture."), "14.000 is not in any quote")

    def test_the_same_number_written_in_another_way(self):
        shown = {"DEBT-2026/3": "The rent covers the payments at least 1.25 times."}
        def verdict(answer):
            return problem(reply(answer, "DEBT-2026/3", "The rent covers the payments at least 1.25 times."), shown)
        self.assertIsNone(verdict("Al menos 1,25 veces."))
        self.assertIsNone(verdict("The 2026 rules say 1.25 times."))
        self.assertEqual(verdict("At least 125 times."), "125 is not in any quote")
        self.assertIsNone(verdict("DEBT-2026/3 says 1.25 times."))
        self.assertEqual(verdict("DEBT-2026/3 says 3 times."), "3 is not in any quote")  # the 3 in the name proves nothing

    def test_line_breaks_do_not_break_a_quote(self):
        self.assertIsNone(problem(reply("Yes.", "A/1", "one  two\nthree"), {"A/1": "Title. One two three."}))

    def test_a_model_that_is_down_is_not_the_same_as_not_found(self):
        def down(_):
            raise OSError
        self.assertEqual(ask("Hi", "staff", down)["status"], "model down")


class Evaluation(unittest.TestCase):
    CASE = {"sections": ["A/1"], "must_say": ["10|ten"], "not_in_documents": False}

    def outcome(self, text, section="A/1", status="answered"):
        return {"status": status, "text": text, "sources": [{"section": section, "quote": ""}]}

    def test_good_and_bad_answers(self):
        self.assertEqual(check(self.CASE, self.outcome("Ten days")), [])
        self.assertTrue(check(self.CASE, self.outcome("100 days")))  # 10 is not 100
        self.assertTrue(check(self.CASE, self.outcome("Ten days", "A/2")))
        self.assertTrue(check(self.CASE, self.outcome("Ten days", status="not found")))

    def test_a_question_without_an_answer(self):
        case = {**self.CASE, "not_in_documents": True}
        self.assertEqual(check(case, self.outcome("", status="not found")), [])
        self.assertTrue(check(case, self.outcome("Ten days")))
        self.assertTrue(check(case, self.outcome("", status="model down")))  # nothing was measured


if __name__ == "__main__":
    unittest.main()
