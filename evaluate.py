"""Asks the questions in questions.json, or in new_questions.json, and prints what passed, what failed and why.

It measures two things apart: did the search show the right section, and was the answer right.
Sections, numbers and refusals are compared by the code. Every answer is printed so a person can read it.
"""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ask import MODEL, ask, load, search, sections_for


def says(text, options):
    return any(re.search(rf"(?<![\d.,]){re.escape(option)}(?!\d)", text, re.IGNORECASE) for option in options.split("|"))


def check(case, outcome):
    """Returns the list of problems. An empty list means the case passed."""
    if case["not_in_documents"]:
        # Only a real refusal counts. A model that is down did not refuse anything.
        return [] if outcome["status"] in ("not found", "not confirmed") else [f"expected a refusal, got {outcome['status']}"]
    if outcome["status"] != "answered":
        return [f"{outcome['status']}: {outcome.get('why', 'the model said it is not there')}"]
    cited = {source["section"] for source in outcome["sources"]}
    return ([f"did not cite {name}" for name in case["sections"] if name not in cited]
            + [f"did not say {word}" for word in case["must_say"] if not says(outcome["text"], word)])


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "questions"
    cases = json.loads(Path(__file__).with_name(name + ".json").read_text())
    documents = load()
    with ThreadPoolExecutor(4) as pool:
        outcomes = list(pool.map(lambda case: ask(case["question"], case["reader"], documents=documents), cases))
    passed, plain, helped, answerable = 0, 0, 0, 0
    for case, outcome in zip(cases, outcomes):
        problems = check(case, outcome)
        passed += not problems
        print(f"{'PASS' if not problems else 'FAIL'}  {case['id']:<18}{outcome['status']}\n      {outcome['text']}")
        for source in outcome["sources"]:
            print(f"      {source['section']}: \"{source['quote']}\"")
        for problem in problems:
            print("      problem:", problem)
        if case["sections"]:
            answerable += 1
            helped += set(case["sections"]) <= set(outcome["shown"])
            plain += set(case["sections"]) <= set(search(case["question"], sections_for(case["reader"], documents)))
    print(f"\nSearch showed every right section: {plain} of {answerable} with the words of the question, "
          f"{helped} of {answerable} with the model's search words added")
    print(f"{passed} of {len(cases)} in {name}.json handled as expected with {MODEL}")


if __name__ == "__main__":
    main()
