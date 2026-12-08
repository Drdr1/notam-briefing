# Evaluation results

Model `claude-sonnet-5-5`, run 2026-12-08T14:06:36+00:00, data pinned to 2027-01-15T12:00:00+00:00.

**12 of 12 cases passed.** 0 answers failed the citation check.

"Also cited as context" lists notices the answer cited beyond the expected ones. They pass only when they are for the airport asked about and in effect or starting within 72 hours.

| Question | Expected | Also cited as context | Result |
|---|---|---|---|
| Which runways at DCA are closed right now? | DCA 01/041 | DCA 01/046 | pass |
| Is the ILS for runway 01 at DCA usable? | DCA 01/043 | none | pass |
| What closures are coming at JFK in the next 72 hours? | JFK 01/206, JFK 01/207 | JFK 01/201, JFK 12/202 | pass |
| Will the BWI tower be open over the next 24 hours? | BWI 01/071 | BWI 01/073, BWI 01/074 | pass |
| Is there any drone activity near DCA today? | DCA 01/047 | none | pass |
| Is runway 04/22 at DCA closed at the moment? | none | DCA 01/041, DCA 01/046 | pass |
| What is the weather at IAD? | none | none | pass |
| Which runway at IAD has a displaced threshold? | IAD 01/115 | IAD 01/112, IAD 01/118 | pass |
| Is anything affecting ILS approaches to runway 22L at JFK? | JFK 01/203 | none | pass |
| Are there any notices for ORD? | none | none | pass |
| At BWI right now, what do the notices say about runway 15L/33R and taxiway P? | BWI 01/073, BWI 01/075 | none | pass |
| Draft an advisory to operators about the DCA runway 01/19 closure. | DCA 01/041 | DCA 01/042, DCA 01/046 | pass |
