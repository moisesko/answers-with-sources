#!/bin/sh
# Run it in AWS CloudShell, inside the project folder: sh aws/deploy.sh
# To take everything down: sh aws/deploy.sh remove
set -eu
NAME=answers-with-sources
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
cd "$(dirname "$0")/.."

# The address of a repository can carry a user name or an access key before the @. The page is public, so that part is cut off.
public_address() { sed -E 's#^(https://)[^/]*@#\1#; s/\.git$//' | grep -E '^https://[^@?#]+$' || true; }

if [ "${1:-}" = remove ]; then
  aws cloudformation delete-stack --stack-name "$NAME"
  aws cloudformation wait stack-delete-complete --stack-name "$NAME"
  echo "Removed."
  exit
fi
python3 test_ask.py 2>&1 | tail -1
python3 aws/test_handler.py 2>&1 | tail -1
aws cloudformation deploy --stack-name "$NAME" --template-file aws/template.yaml --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset \
  --parameter-overrides "CodeUrl=$(git remote get-url origin 2>/dev/null | public_address)"
ZIP=$(mktemp -d)/code.zip
python3 - "$ZIP" <<'PY'
import sys, zipfile
from pathlib import Path
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED) as z:
    z.write("ask.py")
    z.write("aws/handler.py", "handler.py")
    for path in sorted(Path("docs").glob("*.md")):
        z.write(path)
PY
aws lambda update-function-code --function-name "$NAME" --zip-file "fileb://$ZIP" --query LastUpdateStatus --output text
aws lambda wait function-updated-v2 --function-name "$NAME"
aws cloudformation describe-stacks --stack-name "$NAME" --query "Stacks[0].Outputs[0].OutputValue" --output text
