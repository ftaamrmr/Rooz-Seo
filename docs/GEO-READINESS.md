# GEO readiness — recorded HTML evidence, not an AI ranking score

The GEO panel selects relevant recorded findings only for successful HTTP 200
HTML/XHTML pages in the chosen audit. It groups affected pages and notes by
discoverability, content clarity and structured data. Older audits may not
contain the new checks; absence of a finding never means AI visibility is
verified. Partial reports cover only available evidence.

New checks reuse HTML already fetched within the existing approved-domain crawl
budget. No extra request, domain access, script execution, raw JSON-LD
persistence, model call, new infrastructure or feature activation is needed.

- Literal `robots` and `googlebot` HTML meta directives: distinguish
  Googlebot-specific `noindex`/`none`, `nosnippet` and `max-snippet:0`.
  Flag presence as an informational review. Preserve intentional privacy and
  indexing restrictions; do not automatically change these values.
- Count `data-nosnippet` attributes on div/span/section only, without collecting
  their content. This is a markup observation, not proof all content is blocked.
- Within existing bounded inline JSON-LD syntax checks (eight blocks, 64 Ki
  characters per block, 64 nesting levels), inspect literal Product type
  declarations in the top-level object/array or `@graph`. Recognize literal
  Product and schema.org Product IRIs, including type arrays. Report counts
  lacking a nonempty literal name or description field, not raw values.
  Complex value objects are not deemed absent. Contexts, aliases, @nest,
  nested product references and schema validity/completeness are not resolved.
- The report filters existing findings rather than inventing a score or
  positive performance metrics. It cannot infer results for unsuccessful pages,
  headers, robots.txt, rendered JavaScript, or engines' actual citation/index
  state. Review evidence before changing any content.

Google's official guidance notes that additional special structured data is not
required for its generative AI search features. Structured data review is a
content-quality and conventional SEO aid, not an AI inclusion requirement.
See <https://developers.google.com/search/docs/fundamentals/ai-optimization-guide>
and <https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag>.
