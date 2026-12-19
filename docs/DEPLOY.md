# Put Andaaz Se live on AWS (one click, ~20 minutes)

Judges score local and deployed projects the same, but a live **https** link they can open is a big plus,
and the microphone only works on https. This uses one **CloudFormation** template that creates everything:

```
Browser ──https──> Amazon CloudFront ──> EC2 (Streamlit app, IAM role, no keys)
                                            ├─> Amazon S3 (voice notes, auto-deleted after 7 days)
                                            ├─> Amazon Transcribe
                                            ├─> Amazon Bedrock (Strands agent)
                                            ├─> Amazon Polly (read aloud)
                                            └─> Amazon DynamoDB (family cookbook)
```

Cost: about $0.50 a day on `t3.small`, well inside the $200 credits. Delete it after results (last step).

## Before you start

- Steps 1–5 of [AWS_SETUP.md](AWS_SETUP.md) are done, and the app works on your laptop with real AWS.
  (Model access in step 5 is per account, so the deployed app gets it too.)
- The code is pushed to a **public** GitHub repo (the hackathon needs it public anyway).

## Deploy

1. Console, region **N. Virginia (us-east-1)** → search **CloudFormation** → **Create stack** → *With new resources*.
2. **Upload a template file** → choose `deploy/andaaz-se.yaml` from the repo → **Next**.
3. Stack name: `andaaz-se`. **RepoUrl**: your repo's `https://github.com/.../andaaz-se.git`. Leave the rest. **Next**.
4. Next page: leave defaults → **Next**.
5. Tick **"I acknowledge that AWS CloudFormation might create IAM resources"** → **Submit**.
6. Wait for `CREATE_COMPLETE` (5–10 min; CloudFront is the slow part).
7. **Outputs** tab → open **AppUrl** (`https://xxxx.cloudfront.net`). If you see a 502/504, the server is still
   installing; wait 5 more minutes and refresh.
8. Try it on your phone too: record with the mic, then Cook mode → Read it aloud.
9. **📚 Save to the family cookbook**, copy the link, and open it on another phone: the same recipe opens.

## Update after you push new code

Console → **Systems Manager** → **Session Manager** → **Start session** → pick `andaaz-se` → run:

```bash
cd /opt/andaaz && sudo git pull && sudo .venv/bin/pip install -r requirements.txt && sudo systemctl restart andaaz
```

Or from your laptop (use the InstanceId from Outputs):

```bash
aws ssm send-command --instance-ids <InstanceId> --document-name AWS-RunShellScript \
  --parameters 'commands=["cd /opt/andaaz && git pull && .venv/bin/pip install -r requirements.txt && systemctl restart andaaz"]'
```

## If something is wrong

In a Session Manager session:

```bash
sudo tail -50 /var/log/andaaz-setup.log      # did the install finish?
sudo journalctl -u andaaz -n 50              # app errors (e.g. Bedrock access denied)
```

## Delete after the results

CloudFormation → select `andaaz-se` → **Delete**. If it complains the bucket isn't empty, empty the bucket
in S3 first (Outputs → BucketName), then delete again.

## "Your account must be verified before you can add new CloudFront resources"

New AWS accounts sometimes can't create CloudFront (or call Bedrock) until AWS verifies them. Don't wait:

1. Delete the failed stack (CloudFormation → the stack → **Delete**).
2. Create it again with the parameter **HttpsVia = `caddy`**. The server then gets a free Let's Encrypt
   certificate itself, and your link is `https://<server-ip>.sslip.io` (see **Outputs → AppUrl**).
3. Open a free support case (**Support Center → Create case → Account and billing**) asking AWS to verify
   the account for CloudFront and Bedrock. When they do, you can switch back to `cloudfront`.

Until Bedrock is enabled, the app still works end to end: recipes come out as a clearly labelled
**kitchen-table draft** (amounts from the kitchen table, steps in her own words, no AI). Once Bedrock is
enabled, the same app writes full recipes, with nothing to redeploy.
