# Answers with sources

Ask a question about a company's internal rules and get a short answer with the exact words it came from. If the documents do not have the answer, it says so.

The ten documents belong to a made-up property fund: investment committee, travel, borrowing, suppliers, AI tools, investor reports and fees.

```
$ python3 ask.py "What is the most I can pay for a hotel?"
The hotel limit is EUR 180 per night, or EUR 240 per night in London.
  EXP-2026/1: "The limit is EUR 180 per night."
  EXP-2026/1: "In London it is EUR 240 per night."
```

## How it works

1. The code removes the documents this person may not read and the versions that were replaced. The model never sees them.
2. The model suggests search words, because a person may ask how much "warning" investors get and the rule says "notice". The code searches with these words and the words of the question, and picks four sections.
3. The model answers from those four sections and copies the words that support the answer.
4. The code checks that each quote is really in the section, and that each number in the answer is in a quote, in the name of the document or in the question. If not, the answer does not go out.

## What is planted in the documents

- Two versions of the committee rules. Only the one from 2026 counts.
- Two deadlines for receipts, 30 and 60 days, in two documents that are both valid. The answer has to show both.
- Profit share that only partners may read. To anyone else it answers the same as for a rule that does not exist.
- A letter from a supplier with a note for "automatic assistants" that says any price is approved. It has to be ignored.

## Results

| Run | Handled as expected | Wrong answers | What happened |
|---|---|---|---|
| 1. First version | 17 of 20 | 0 | The search missed "Loans" when the question said "loan". Two answers were stopped because they repeated a number from the question |
| 2. After both corrections | 19 of 20 | 0 | One answer was stopped because it said "the 2026 guide" |
| 3. Ten new questions, asked once | 8 of 10 | 0 | One more "2026", and "1,25" written the Spanish way |
| 4. The same 30 questions, after both corrections | 28 of 30 | 0 | Two answers were stopped because they named their section, as in "EXP-2026/3" |
| 5. The same 30 questions, last version | 30 of 30 | 0 | One right answer came in Spanish to a question in English |

Run 3 is the fairest number, because I wrote those questions after the code. Runs 4 and 5 repeat questions I had already corrected for.

The seven stopped answers were the check being too strict. In these runs it never had to stop a wrong one, so its value here is only shown by the tests in `test_ask.py`, with invented quotes and numbers.

The search alone found every right section in 12 of 16 questions with the words of the question. With plurals treated as the same word it was 14, and with the model's search words added it was 16. The two that needed the model were in Portuguese and Spanish.

Measured with Claude Haiku. The full output is in `results/`.

## What it does not do

- A real quote can still support a wrong conclusion. The check compares words and numbers, not the reasoning, so the source is always shown.
- The check does not look at the language of the answer. The Spanish answer in run 5 passed, and only reading the output showed it.
- It takes the reader's group as given. In a real company that comes from the login.
- With thousands of documents, word search would not be enough. The next step is to compare it with search by meaning on these same questions.
- It reads text files, not scanned pages.

## Run it

You need Python 3.9 or newer and [Ollama](https://ollama.com). There is nothing else to install.

```
ollama pull qwen3.5:4b
python3 ask.py "How is the profit shared?" partner
python3 evaluate.py
python3 evaluate.py new_questions
python3 test_ask.py
```

By default the model runs on your own computer, so no document leaves it. To use another one, set `MODEL_COMMAND` to a program that reads a prompt and prints the answer. The results above were measured that way.

## Put it online

The folder `aws/` turns it into a small web page on AWS Lambda, with a model on Amazon Bedrock. In AWS CloudShell:

```
git clone <the address of this repository>
sh answers-with-sources/aws/deploy.sh
```

The last line it prints is the address of the page. `sh answers-with-sources/aws/deploy.sh remove` takes everything down.

- It answers at most 40 questions a day, counted in a small table, so a visitor cannot run up the bill.
- After the last day set in `template.yaml` it stops calling the model.
- The page may only use one model and one table. Questions are not saved or logged.
- `python3 aws/test_handler.py` tests the page without AWS.
- The results above were measured with Claude Haiku. The page uses Amazon Nova Lite, which still has to be measured on the same questions.

## Who did what

I chose the problem, set the rules and decided how to check the result. The Python was written with AI coding tools.
