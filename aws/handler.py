"""Puts the assistant on a web page with AWS Lambda.

Two things stop the bill: a limit of questions per day and a date when it switches itself off.
The questions are not saved or logged.
"""
import base64
import html
import os
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs

from ask import ask, load

DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "40"))
LAST_DAY = os.environ.get("LAST_DAY", "2027-06-20")
LONGEST_QUESTION = 300
CODE_URL = os.environ.get("CODE_URL", "")  # deploy.sh fills it with the address of this repository
EXAMPLES = ("What is the most I can pay for a hotel?", "Quantos orçamentos preciso para uma compra de 14 mil euros?", "What is the wifi password?")
HEADERS = {
    "content-type": "text/html; charset=utf-8",
    "cache-control": "no-store",
    "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    "referrer-policy": "no-referrer",
    "x-content-type-options": "nosniff",
}
PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Answers with sources</title><style>
body{font:17px/1.55 Georgia,serif;color:#1d2a26;background:#fff;max-width:40rem;margin:0 auto;padding:2rem 1.2rem}
h1{font-size:1.7rem;line-height:1.2;margin:0 0 .4rem}label{display:block;font-weight:bold;margin:1.4rem 0 .3rem}
textarea,select,button{font:inherit;color:inherit}textarea{width:100%;box-sizing:border-box;padding:.6rem;border:1px solid #6d7a75;border-radius:6px}
select{padding:.45rem;border:1px solid #6d7a75;border-radius:6px;background:#fff}button{margin-top:1rem;padding:.6rem 1.2rem;border:0;border-radius:6px;background:#1f5c4a;color:#fff;cursor:pointer}
:focus-visible{outline:3px solid #e0a100;outline-offset:2px}.answer{margin-top:2rem;padding-top:1.2rem;border-top:1px solid #c9d1ce}
blockquote{margin:.8rem 0;padding:.6rem .9rem;background:#eef3f1;border-radius:6px}cite{display:block;font-style:normal;font-size:.9rem;color:#4b5a54}.small{margin-top:2.2rem;font-size:.92rem;color:#4b5a54}.small ul{padding-left:1.2rem}a{color:#1f5c4a}</style>
<h1>Answers with sources</h1><p>Ask about the internal rules of a made-up property fund. Every answer shows the words it came from. If the documents do not have it, the page says so.</p>
<form method="post"><label for="q">Your question</label><textarea id="q" name="q" rows="2" maxlength="300" required>QUESTION</textarea>
<label for="r">Who is asking</label><select id="r" name="r"><option value="staff"STAFF>Staff</option><option value="partner"PARTNER>Partner, who can read more documents</option></select><br><button>Ask</button></form>
RESULT<div class="small"><p>Questions to try:</p><ul>EXAMPLES</ul><p>English, Portuguese and Spanish work. Please do not type personal data.CODE</p></div></html>"""


def today():
    return datetime.now(timezone.utc).date().isoformat()


def one_more_today(day):
    """Counts this question. The table refuses the count when the day is full, so two people at once cannot pass the limit."""
    import boto3
    from botocore.exceptions import ClientError
    try:
        boto3.client("dynamodb").update_item(
            TableName=os.environ["TABLE"], Key={"day": {"S": day}},
            UpdateExpression="ADD questions :one", ConditionExpression="attribute_not_exists(questions) OR questions < :limit",
            ExpressionAttributeValues={":one": {"N": "1"}, ":limit": {"N": str(DAILY_LIMIT)}})
        return True
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def bedrock(prompt):
    """Sends one prompt to a model on Amazon Bedrock. A failure becomes OSError, which ask.py already handles."""
    import boto3
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError
    client = boto3.client("bedrock-runtime", config=Config(read_timeout=20, connect_timeout=3, retries={"total_max_attempts": 2}))
    try:
        reply = client.converse(modelId=os.environ["MODEL_ID"], messages=[{"role": "user", "content": [{"text": prompt}]}],
                                inferenceConfig={"temperature": 0, "maxTokens": 500})
        return "".join(part.get("text", "") for part in reply["output"]["message"]["content"])
    except (BotoCoreError, ClientError) as error:
        raise OSError(type(error).__name__) from error


def page(result="", question="", reader="staff", status=200):
    values = {"QUESTION": html.escape(question), "STAFF": " selected" * (reader == "staff"), "PARTNER": " selected" * (reader == "partner"),
              "EXAMPLES": "".join(f"<li>{example}</li>" for example in EXAMPLES), "RESULT": result,
              "CODE": f' <a href="{html.escape(CODE_URL)}">Code and test results</a>' if re.fullmatch(r"https://[^@?#\s]+", CODE_URL) else ""}
    body = PAGE
    for name in ("CODE", "EXAMPLES", "STAFF", "PARTNER", "RESULT", "QUESTION"):  # the visitor's text goes in last, so it is never read as a slot
        body = body.replace(name, values[name], 1)
    return {"statusCode": status, "headers": HEADERS, "body": body}


def say(text):
    return f'<div class="answer" role="status"><p>{html.escape(text)}</p></div>'


def show(outcome):
    quotes = "".join(f"<blockquote>{html.escape(s['quote'])}<cite>{html.escape(s['section'])}</cite></blockquote>" for s in outcome["sources"])
    return f'<div class="answer" role="status"><p>{html.escape(outcome["text"])}</p>{quotes}</div>'


def main(event, context=None, chat=bedrock, count=one_more_today, day=None):
    day = day or today()
    if event["requestContext"]["http"]["method"] != "POST":
        return page()
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8", "replace")
    form = parse_qs(raw)
    question = form.get("q", [""])[0].strip()[:LONGEST_QUESTION]
    reader = "partner" if form.get("r") == ["partner"] else "staff"
    if not question:
        return page(say("Please type a question."), status=400)
    if day > LAST_DAY:
        return page(say("This demonstration has ended. The code and the test results are still on GitHub."), question, reader)
    if not count(day):
        return page(say("Today's questions are used up. Please come back tomorrow."), question, reader, 429)
    return page(show(ask(question, reader, chat, load())), question, reader)
