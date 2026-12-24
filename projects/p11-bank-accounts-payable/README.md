# P11 · Governed Accounts Payable for a Bank

An invoice-processing service for a bank's accounts-payable team, where the LLM only reads invoices and every payment decision is made by rules, policy and named people.

## Problem
A bank's accounts-payable team keys in hundreds of supplier invoices a month, matches each one to a purchase order and goods receipt, and routes it for approval by amount. Errors are expensive: duplicate payments, invoices billed above the PO price, and bank-detail-change fraud, where a fake invoice asks for payment to a new account. Auditors also expect approval thresholds, segregation of duties (no one approves their own invoice) and a full audit trail. This system automates the reading and checking, and leaves the decisions to policy and people.

## Architecture
> _Diagram: to add (invoice in → extraction → policy checks → approval routing → human approval → payment instruction → audit log)._

## Stack
> _To add._

## Run locally
> _To add: offline tests, then the full governed stack._

## Security and financial controls
> _To add._

## Evaluation
> _To add: what the tests prove._

## Deployment
> _To add._

## Known limits
> _To add._

## What I'd improve
> _To add._
