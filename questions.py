"""The 10 questions. Chosen before any player answered them.

expected = the correct answer, checked in the contract text
accept   = the pattern an answer must contain to count as correct
proof    = where the answer is in the contract: (section, words to look for)
"""
QUESTIONS = [
    # Easy: the question uses almost the same words as the contract
    {"id": 1, "type": "easy",
     "question": "Which US state's law governs the strategic alliance agreement between FTE Networks and EDGE Communications Solutions?",
     "expected": "Texas", "accept": r"texas",
     "proof": [("25. Choice of Law/Forum", "laws of the State of Texas")]},
    {"id": 2, "type": "easy",
     "question": "In the strategic alliance agreement between VirtualScopics and PPD Development, how many days before the end of the term must a party give notice to stop the automatic renewal?",
     "expected": "30 days", "accept": r"\b30\b|thirty",
     "proof": [("1. Term", "at least 30 days prior")]},
    {"id": 3, "type": "easy",
     "question": "On what date does the GAINSCO sponsorship agreement with Stallings Capital Group end?",
     "expected": "December 31, 2010", "accept": r"dec\w*\.? 31(st)?,? 2010|31(st)? dec\w*\.?,? 2010|2010-12-31",
     "proof": [("1. Term", "extend through December 31, 2010")]},

    # Different words: the question does not use the contract's words
    {"id": 4, "type": "different words",
     "question": "After someone stops being a restaurant developer for El Pollo Loco, how long must they wait before they can run a rival chicken fast-food place in the same area?",
     "expected": "2 years", "accept": r"\b2\b.{0,3}years?|\btwo\b.{0,6}years?|\b24\b.{0,3}months?",
     "proof": [("20.1 Covenant Not to Compete", "two (2) years thereafter")]},
    {"id": 5, "type": "different words",
     "question": "In Biopure's agency agreement, how much time must the products still have before they go bad when they are sent to the customer?",
     "expected": "at least 12 months", "accept": r"\b12\b|twelve|\b(1|one)\b.{0,3}year",
     "proof": [("2.6 Warranty", "shelf life of at least twelve (12) months")]},
    {"id": 6, "type": "different words",
     "question": "In the Agape ATP supply agreement with Organic Preparations, how many days does the buyer have to complain about faulty goods after getting them?",
     "expected": "7 days", "accept": r"\b7\b|seven",
     "proof": [("5.3 Rejection of defective products", "within seven (7) days after receipt")]},
    {"id": 7, "type": "different words",
     "question": "If another company buys MiddleBrook Pharmaceuticals, how much warning must MiddleBrook give to get out of its deal with DoctorDirectory.com?",
     "expected": "60 days", "accept": r"\b60\b|sixty",
     "proof": [("Section 18 (d) Termination and Fees", "upon 60 days notice for a Change of Control")]},

    # Several facts: the answer has to be put together
    {"id": 8, "type": "several facts",
     "question": "On what date does the first (initial) term of the strategic alliance agreement between Energous and Dialog Semiconductor run out?",
     "expected": "November 6, 2023 (starts November 6, 2016, lasts 7 years)",
     "accept": r"nov\w*\.? [56](th)?,? 2023|[56](th)? nov\w*\.?,? 2023|2023-11-0[56]",
     "proof": [("First paragraph (start date)", "November 6, 2016"),
               ("15.1 Term (7 years)", "initial term of seven (7) years")]},
    {"id": 9, "type": "several facts",
     "question": "In the Teardrop golf endorsement agreement, what is the retainer fee for 1997 plus the bonus if Brett Ogle wins the Masters once that year? Give the total in dollars.",
     "expected": "$130,000 ($70,000 retainer + $60,000 bonus)", "accept": r"130,?000",
     "proof": [("1 (f) Definitions (the Masters is a Major Tournament)", "the Masters"),
               ("8. Retainer Fee ($70,000 for 1997)", "(70,000)"),
               ("9. Tournament Bonuses ($60,000 for a Major)", "($60,000)")]},
    {"id": 10, "type": "several facts",
     "question": "In the MPLX transportation services agreement between Marathon Petroleum and Marathon Pipe Line from June 2015, how many years can the agreement last after the project's in-service date if it renews as many times as allowed?",
     "expected": "25 years (15 + 5 + 5)", "accept": r"\b25\b|twenty[- ]five",
     "proof": [("2.1 Effective Date and Term (15 years)", "fifteen (15) year"),
               ("2.2 Renewal (two times 5 years)", "two (2) renewal terms of five (5) years")]},
]
