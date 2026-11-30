# Step 11.7b.5a - reviewed existing temperature units

Trina EN 2025 A has a broken text encoding of the Celsius glyph (`ぎ`), while
page 2 visually shows °C. Trina PL embeds the temperature values in images.
JA Solar Global-PL-20250609C actually prints negative Isc coefficient.

The HTML-anchored approval CLI now accepts an optional `--visual-review` JSON.
This only corroborates EXISTING temperature values. It cannot supply missing
values, change signs, clear domain conflicts, bypass URL/model/power checks,
or replace the PDF hash or original evidence. The raw row must exactly match
one extracted REVIEW_REQUIRED row on the requested page, with the demonstrated
corrupted suffix. The number must match both the reviewed value and Gold.
The ordinary parser and the STC-anchored importer remain unchanged.
The original evidence and review manifest are stored in the approval evidence.
The operator still must visually verify the exact product/document and use
`--confirm-visual --approve` for the write. No automatic approval.

The first candidate is Trina 460 W /4255. The supplied manifest is bound to the
uploaded EN PDF hash, page 2 and exact product/PDF URLs from the earlier queue.
It confirms only the units of the three already recorded coefficients.
The missing 25 A fuse is independently extracted by the ordinary parser.
If the current Gold row or evidence has changed, preview must fail closed.
No database migration, network access or changes to the prior approval method.
This is not OCR, not general font decoding, and not a general PDF repair.
