# DriveWorth

**Machine learning: used car and bike pricing for Pakistan**

**Live:** https://driveworth.twinstackstudio.com

Used-car pricing for Pakistan, from a 1989 Mehran to this year's Fronx. DriveWorth prices a car from its condition, history and papers, points out where the story does not add up, and tells you what to say when you sit down to agree a price.

![DriveWorth home page with the headline "Know the real price of any car in Pakistan" beside a live price board showing a Toyota Corolla Altis valued by model year.](./assets/driveworth-home.png)

> **Note:** The used-car listings are simulated from a catalogue, not scraped, so the accuracy describes that simulated market and valuations are expert-informed estimates. Real sale prices reported by users are collected to calibrate the model over time.

## What it does

- Price model chosen from Ridge, Random Forest and Gradient Boosting by cross-validation: 96.7% accurate on 22,500 held-out listings, 98.3% within ±10%
- A four-step valuation with twenty plain questions, eight inspection section scores, or the full 135-item inspection checklist; an inspection report PDF fills itself in
- Every result has a price range, a factor-by-factor breakdown, red flags and a bargaining brief
- Deal Check gives a verdict on a seller's asking price with an opening offer and a walk-away price
- Five-year price forecast with sell or hold advice, side-by-side compare and a market overview
- A car-savvy chat assistant on the site and on WhatsApp that understands Roman Urdu questions and nicknames
- Cars and bikes, with a live price board on the home page

## Screenshots

| Valuation | Deal Check |
| --- | --- |
| ![Valuation](./assets/driveworth-1.png) | ![Deal Check](./assets/driveworth-2.png) |

| Compare | Market |
| --- | --- |
| ![Compare](./assets/driveworth-3.png) | ![Market](./assets/driveworth-4.png) |

## Architecture

```mermaid
flowchart LR
  U[Buyer / seller] --> UI[React app<br/>valuation · deal check · garage]
  WA[WhatsApp] --> BOT[WhatsApp bot]
  UI --> API[Flask API]
  BOT --> API
  API --> VAL[Valuation model<br/>gradient boosting, scikit-learn]
  CAT[Pakistan car + bike catalogue] --> VAL
  MKT[Market calibration<br/>listing prices] --> VAL
  API --> PDF[Inspection report<br/>PDF parsing]
  API --> CHAT[AI chat<br/>rules first, self-hosted LLM for open questions]
  API --> DB[(SQLite<br/>accounts · garage)]
```

## Tech stack

Python · scikit-learn · pandas · Gradient Boosting · LLM chat assistant · WhatsApp Cloud API · Flask · SQLite · React

## Source code

The source code is private. This repository shows what the project does and what it found. I'm happy to walk through the code and design in an interview.

© 2026 Wasil Nadeem. All rights reserved.
