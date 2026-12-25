# Texting sign-in codes in India (spec Q5)

irl. signs people in with a 6-digit code texted to their Indian mobile number. The backend makes the
code, stores a hash of it and asks an `SmsSender` to deliver the text (`backend/irl_api/auth/sms.py`).
Right now only the `console` sender exists, which writes the code to the log in development.

This page compares the ways to deliver those codes. Prices are from each provider's own pages,
checked on 25 Dec 2026, before GST. The decision is Athul's.

## The rule that shapes everything: DLT

TRAI requires every business SMS in India, OTPs included, to be registered on a telecom operator's
DLT portal (Jio, Airtel, Vi, BSNL and others). That means:

- **A registered business.** Exotel's guide lists company PAN, certificate of incorporation, GST
  certificate, an authorisation letter, and ID and address proof. A sole proprietor can use a personal
  PAN, but GST is still asked for.
- **A fee:** about ₹5,900 + GST on Jio, Airtel and Vi, 3 to 7 business days to approve, then 5 to 7
  days to sync across operators.
- **A sender ID** (a 6-letter header such as `IRLAPP`) and an **approved message template** for the code text.

Source: [Exotel, DLT entity registration](https://developer.exotel.com/docs/sms-support/dlt-entity-registration),
[MSG91, DLT registration in India](https://msg91.com/help/dlt-registration-in-india).

So the real choice is between doing DLT now and using a service that has already done it for you.

## The options

| Option | Price per code | DLT on your side | What changes in irl. |
| --- | --- | --- | --- |
| **Message Central VerifyNow** | from ₹0.30 | No: shared, already registered sender | New sender class; VerifyNow makes and checks the code itself |
| **2Factor** | ₹0.165 | Yes | New sender class only |
| **MSG91** | Not shown on its public page (rate card after sign-up) | Yes | New sender class only |
| **Fast2SMS** (DLT route) | ₹0.25, falling to ₹0.11 with large top-ups; ₹100 minimum | Yes | New sender class only |
| **Twilio** | $0.0832 (roughly ₹7) | Yes, through Twilio | New sender class only |
| **Firebase phone auth** | $0.07 (roughly ₹6) after 10 free a day | No: Google sends | Bigger: app signs in with Firebase, backend checks Firebase tokens |
| **WhatsApp authentication message** | ₹0.115 | No DLT, but a Meta business account and an approved template | New sender class; only reaches people on WhatsApp |

Details:

- **Message Central VerifyNow.** "You do not need a Sender ID or DLT registration to start sending
  OTPs in India." Pay only for delivered codes, free test credits, pay as you go. The sender and the
  message wording are fixed; you can add your brand name after the first top-up. It works as a verify
  service: their API sends a code and later checks what the person typed, so irl.'s backend would hand
  over code making for this provider. I couldn't see what account checks they ask for at sign-up.
  [Pricing](https://www.messagecentral.com/product/verify-now/pricing-india).
- **2Factor.** ₹0.165 per OTP (down from ₹0.25), charged only when delivered within 15 seconds.
  Pack sizes and minimums aren't on the page. [Pricing](https://2factor.in/v3/bulk-sms-pricing.html).
- **MSG91.** The page says SMS OTP is "billed per rate card" without the figure, there's no trial, and
  you top up a wallet to test. Widely used in India and has a ready OTP widget.
  [Pricing](https://msg91.com/in/pricing/otpwidget).
- **Fast2SMS.** DLT route slabs from ₹0.25 (₹100 to ₹3,999 top-up) to ₹0.11 (₹6 lakh+), 18% GST on
  top. Its no-DLT "Quick SMS" route sends from a random number at ₹7.00 per text, which looks like spam
  to people and costs more. [Pricing](https://fast2sms.com/pricing).
- **Twilio.** $0.0832 per segment to India. Reliable and well documented, but the most expensive here,
  and Indian delivery still needs DLT registration. [Pricing](https://www.twilio.com/en-us/sms/pricing/in).
- **Firebase phone auth.** Google sends the text, so there's no DLT paperwork. $0.07 per SMS to India,
  first 10 a day free, needs the paid (Blaze) plan; 3,000 texts a day on plain Firebase Auth.
  The catch is the rewrite: the app would sign in through the Firebase SDK (a development build,
  not Expo Go) and the backend would trust Firebase's token instead of its own codes, so the current
  OTP endpoints, limits and tests would change. [Pricing](https://cloud.google.com/identity-platform/pricing),
  [limits](https://firebase.google.com/docs/auth/limits).
- **WhatsApp.** The cheapest per message: ₹0.115 + GST per delivered authentication message, as listed
  by Interakt (a WhatsApp partner); Meta's own rate card loads in a page I couldn't read.
  Needs a Meta Business account, a phone number for WhatsApp Business and an approved
  authentication template. It only reaches people who use WhatsApp, so most apps offer it beside SMS,
  not instead of it. [Meta pricing docs](https://developers.facebook.com/docs/whatsapp/pricing),
  [Interakt's India rates](https://www.interakt.shop/whatsapp-business-api/whatsapp-business-api-pricing/).

## Recommendation

**For Phase 0 and the beta: Message Central VerifyNow.** It's the only option that texts from a proper
sender without irl. first becoming a registered business and paying about ₹5,900 + GST per DLT
portal. At ₹0.30 a code, 1,000 sign-ins cost about ₹300, and it has free test credits. The trade-offs
are a fixed message text and a small backend change, because VerifyNow checks the code itself.

**Once irl. is a registered business: move to 2Factor or MSG91 with your own DLT sender.** You get your
own `IRLAPP` sender and wording at about half the price, and the backend goes back to making its own codes.

Firebase would also skip DLT, but at roughly 20 times the price per text and with a rewrite of sign-in,
it isn't simpler for irl. WhatsApp is worth adding later as a second, cheaper way in.

Whichever you pick, the code change is the same shape: one sender class in `backend/irl_api/auth/sms.py`,
selected by `SMS_PROVIDER`, with its key in `backend/.env`, plus tests. Sign-up, top-up and any
business paperwork are yours to do.
