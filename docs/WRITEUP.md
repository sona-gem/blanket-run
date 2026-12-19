# Blanket Run hackathon writeup

[Live app](https://blanket-run-rqbe8f.amplify.app/) · [Public source code](https://github.com/sona-gem/blanket-run)

## Problem

Winter donation drives can have blankets and jackets ready at several collection points while shelters have different, changing needs. Coordinators and volunteers need a shared view of stock, requests, and pickups so two people don't set out for the same bundle and the shelter can update a run in progress.

## What we built

Blanket Run gives coordinators a stock dashboard, shelters a request editor, and volunteers a pickup form and a list of their runs. The map shows nearby shelters and straight-line distances from a selected collection point. A winter railway scene welcomes users, and the dispatch screens retain their coverage labels alongside the winter scenery.

When two volunteers try to claim the last ten blankets, one transaction reserves both the stock and the shelter's need. If the other claim fails, the volunteer can review an alternative quantity, collection point, or shelter when one is available. If a shelter changes its request, the volunteer can keep or adjust the claimed quantity, cancel the run to release its stock, or confirm delivery. The demo uses synthetic Kottayam-area collection points and shelters.

## Where AWS fits

The Python API runs on AWS Lambda behind a Function URL. Amazon DynamoDB keeps Stock, Requests, Claims, and Activity data. Conditional transactions enforce stock and need limits and protect retries. Amazon SNS sends best-effort emails for new claims and request changes when configured. AWS Amplify Hosting serves the deployed frontend. See the [architecture](ARCHITECTURE.md) and [AWS setup](../infra/README.md).

The role picker is for the demo and the API uses synthetic data. The runs endpoint scans claims at demo scale.

## AI coding tools used

OpenAI Codex assisted with implementation, debugging, tests, and documentation. OpenAI ImageGen created the original snowy forest backdrop.
