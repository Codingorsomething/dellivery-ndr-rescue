# Discovery note: Dellivery NDR Rescue

## Users
- Customers whose cash-on-delivery parcel failed, replying in English, Hinglish, Hindi or Tamil.
- The NDR desk (40 people, Gurugram), who handle what the agent cannot.
- The Head of Last-Mile Operations, who tracks rescue rate and cost. Brands pay for each return.

## Today's process
The desk calls customers from a spreadsheet, reaches about 35%, often after the parcel is already marked for return. Each return costs the brand INR 150-200.

## Success metrics (4 weeks)
- RTO rate on pilot brands: 31% to below 24%.
- Re-attempt success: above 70% (needs courier delivery data).
- Median time to resolve: under 2 hours.
- Customers reached within 30 minutes of the failed attempt.
- Cost per rescued shipment: at or below INR 10.

## Scope
Poll the TMS, contact customers on web chat, reschedule (today to +3 days, no Sunday), correct addresses with a pincode check, switch to prepaid, confirm RTO, honour STOP, hand off to the desk.

## Non-scope
Real WhatsApp or phone numbers (voice is a browser demo), taking payments (the TMS sends the link), refunds or discounts, courier routing.

## Workflow decisions
- Code decides actions; an LLM only helps classify unclear messages.
- Every shipment change is confirmed by the customer and sent with an idempotency key.

## Risks
| Risk | Response |
|---|---|
| TMS errors or lost responses | Retries, idempotency keys, verification, handoff |
| Double-booked re-attempt | Same key for the same decision |
| Personal data sent to an LLM | Addresses parsed locally; full audit still needed |
| Unusual phrasing misread | Confirm before writing; human takeover |
| Free hosting sleeps | Wake before use; paid always-on hosting in a pilot |

## Week 1 measurements
Contact and reply rate, correct-outcome rate from desk review, wrong or duplicate writes (target zero), handoff rate, opt-outs, cost per rescue.
