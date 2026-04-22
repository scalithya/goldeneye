# Link Rendering Architecture - GoldenEye v2

## Component Hierarchy

```
┌─────────────────────────────────────────────────────────┐
│                     App.tsx                              │
│                 (Main Application)                       │
└────────────────┬────────────────┬───────────────────────┘
                 │                │
        ┌────────▼───────┐  ┌────▼──────────────┐
        │ ReportDisplay  │  │ DualReportDisplay │
        │   Component    │  │    Component      │
        └────────┬───────┘  └────┬──────────────┘
                 │                │
                 │    ┌───────────┴──────────────┐
                 │    │                           │
        ┌────────▼────▼──────┐         ┌─────────▼──────────┐
        │  SafeMarkdownLink  │         │  SourceCitation    │
        │    Component       │         │    Component       │
        └────────┬───────────┘         └─────────┬──────────┘
                 │                               │
                 └───────────┬───────────────────┘
                             │
                    ┌────────▼────────┐
                    │  Icon Components│
                    │  - ExternalLink │
                    │  - Shield       │
                    │  - AlertTriangle│
                    └─────────────────┘
```

## Data Flow

```
┌──────────────────────────────────────────────────────────────┐
│                     Report Data Source                        │
│         (Gemini API / OpenAI API / Database)                 │
└──────────────────┬───────────────────────────────────────────┘
                   │
                   │ Raw Markdown + HTML
                   ▼
┌──────────────────────────────────────────────────────────────┐
│                    ReactMarkdown                              │
│              rehypePlugins: [rehypeSanitize]                 │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  Component Mapping:                                   │   │
│  │  a → SafeMarkdownLink                                 │   │
│  │  h1-h6 → Styled headers                               │   │
│  │  p → Styled paragraphs                                │   │
│  └──────────────────────────────────────────────────────┘   │
└──────────────────┬───────────────────────────────────────────┘
                   │
                   │ Sanitized HTML
                   ▼
┌──────────────────────────────────────────────────────────────┐
│                 SafeMarkdownLink                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ 1. URL Validation                                     │   │
│  │    ├─ Protocol check (http/https only)               │   │
│  │    ├─ Malformed URL detection                        │   │
│  │    └─ XSS pattern detection                          │   │
│  │                                                        │   │
│  │ 2. DOMPurify Sanitization                             │   │
│  │    ├─ Strip script tags                               │   │
│  │    ├─ Remove event handlers                          │   │
│  │    └─ Clean attributes                               │   │
│  │                                                        │   │
│  │ 3. Security Classification                            │   │
│  │    ├─ HTTPS (secure) → No warning                    │   │
│  │    ├─ HTTP (insecure) → Shield icon                  │   │
│  │    └─ Invalid → Alert triangle                       │   │
│  │                                                        │   │
│  │ 4. Accessibility Layer                                │   │
│  │    ├─ ARIA labels                                     │   │
│  │    ├─ Focus indicators                                │   │
│  │    └─ Touch targets (44x44px)                        │   │
│  └──────────────────────────────────────────────────────┘   │
└──────────────────┬───────────────────────────────────────────┘
                   │
                   │ Safe Link Element
                   ▼
┌──────────────────────────────────────────────────────────────┐
│                    Browser DOM                                │
│           <a href="..." target="_blank"                      │
│              rel="noopener noreferrer"                       │
│              aria-label="..."                                │
│              class="...">                                    │
│             {children}                                        │
│             <ExternalLinkIcon />                              │
│           </a>                                               │
└──────────────────────────────────────────────────────────────┘
```

## Security Pipeline

```
┌─────────────────────────────────────────────────────────────┐
│                      Input URL                               │
│  Examples:                                                   │
│  - https://example.com/article                              │
│  - javascript:alert('XSS')                                  │
│  - http://insecure.com                                      │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│              Step 1: DOMPurify Sanitization                  │
│  ┌────────────────────────────────────────────────────┐    │
│  │ const sanitized = DOMPurify.sanitize(url, {        │    │
│  │   ALLOWED_TAGS: [],                                │    │
│  │   ALLOWED_ATTR: []                                 │    │
│  │ });                                                 │    │
│  └────────────────────────────────────────────────────┘    │
│  Strips: <script>, onclick, onerror, etc.                  │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│              Step 2: Protocol Validation                     │
│  ┌────────────────────────────────────────────────────┐    │
│  │ const url = new URL(sanitized);                    │    │
│  │ if (url.protocol !== 'http:' &&                    │    │
│  │     url.protocol !== 'https:') {                   │    │
│  │   return INVALID;                                  │    │
│  │ }                                                   │    │
│  └────────────────────────────────────────────────────┘    │
│  Rejects: javascript:, data:, file:, etc.                  │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│              Step 3: Security Classification                 │
│  ┌────────────────────────────────────────────────────┐    │
│  │ if (url.protocol === 'https:') {                   │    │
│  │   return SECURE;                                   │    │
│  │ } else if (url.protocol === 'http:') {             │    │
│  │   return INSECURE;                                 │    │
│  │ }                                                   │    │
│  └────────────────────────────────────────────────────┘    │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│              Step 4: Render Decision                         │
│  ┌────────────────────────────────────────────────────┐    │
│  │ SECURE   → <a> with external icon                  │    │
│  │ INSECURE → <a> with shield icon                    │    │
│  │ INVALID  → <span> with alert icon                  │    │
│  └────────────────────────────────────────────────────┘    │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│                   Safe Rendered Output                       │
└─────────────────────────────────────────────────────────────┘
```

## Source Citation Variants

```
┌──────────────────────────────────────────────────────────────┐
│              SourceCitation Component                         │
│                                                               │
│  Props:                                                       │
│  - sources: Source[]                                          │
│  - variant: 'list' | 'inline' | 'narrative'                  │
│  - maxVisible: number                                         │
└──────────┬───────────────┬───────────────┬──────────────────┘
           │               │               │
           ▼               ▼               ▼
    ┌──────────┐   ┌──────────┐   ┌──────────────┐
    │   LIST   │   │  INLINE  │   │  NARRATIVE   │
    │ VARIANT  │   │ VARIANT  │   │   VARIANT    │
    └─────┬────┘   └─────┬────┘   └──────┬───────┘
          │              │                │
          ▼              ▼                ▼
```

### List Variant Output
```
Sources (3)
1. TechCrunch Article                [Copy]
   (techcrunch.com)
2. VentureBeat Article                [Copy]
   (venturebeat.com) 2025-10-23
3. Example Article                    [Copy]
   (example.com)
```

### Inline Variant Output
```
Sources: Article 1 • Article 2 • Article 3 +5 more
```

### Narrative Variant Output
```
→ TechCrunch Article
→ VentureBeat Article 2025-10-23
→ Example Article
+ 10 more sources
```

## Accessibility Architecture

```
┌─────────────────────────────────────────────────────────────┐
│              Accessibility Layers                            │
└──────────────────┬──────────────────────────────────────────┘
                   │
    ┌──────────────┼──────────────┬──────────────┐
    │              │              │              │
    ▼              ▼              ▼              ▼
┌────────┐  ┌─────────┐  ┌──────────┐  ┌──────────┐
│ Visual │  │  ARIA   │  │ Keyboard │  │  Touch   │
│ Layer  │  │  Layer  │  │  Layer   │  │  Layer   │
└────┬───┘  └────┬────┘  └─────┬────┘  └────┬─────┘
     │           │             │            │
     └───────────┴──────┬──────┴────────────┘
                        │
                        ▼
             ┌──────────────────────┐
             │   Rendered Link      │
             │                      │
             │ Visual Indicators:   │
             │ - Color (blue)       │
             │ - Icons (external)   │
             │ - Underline (hover)  │
             │                      │
             │ ARIA Attributes:     │
             │ - aria-label         │
             │ - role="link"        │
             │ - aria-live (errors) │
             │                      │
             │ Keyboard Support:    │
             │ - Tab navigation     │
             │ - Enter activation   │
             │ - Focus indicators   │
             │                      │
             │ Touch Optimization:  │
             │ - 44x44px minimum    │
             │ - Touch-manipulation │
             │ - Generous padding   │
             └──────────────────────┘
```

## State Management

```
┌─────────────────────────────────────────────────────────────┐
│              SourceCitation State Flow                       │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
         ┌─────────────────┐
         │ Initial State:  │
         │ expanded=false  │
         │ copiedIndex=null│
         └────────┬────────┘
                  │
         ┌────────┴────────┐
         │                 │
         ▼                 ▼
  ┌──────────┐      ┌──────────┐
  │ User     │      │ User     │
  │ Clicks   │      │ Clicks   │
  │ "Show    │      │ "Copy    │
  │  All"    │      │  URL"    │
  └────┬─────┘      └─────┬────┘
       │                  │
       ▼                  ▼
  ┌──────────┐      ┌──────────────┐
  │ expanded │      │ navigator.   │
  │ = true   │      │ clipboard.   │
  │          │      │ writeText()  │
  │ Show all │      │              │
  │ sources  │      │ copiedIndex= │
  │          │      │ current      │
  └────┬─────┘      └──────┬───────┘
       │                   │
       │                   │ (after 2s)
       │                   ▼
       │            ┌──────────────┐
       │            │ copiedIndex= │
       │            │ null         │
       │            │              │
       │            │ Reset state  │
       └────────────┴──────────────┘
```

## Component Dependencies

```
┌─────────────────────────────────────────────────────────────┐
│                   External Dependencies                      │
└──────────────────┬──────────────────────────────────────────┘
                   │
      ┌────────────┼────────────┬────────────┐
      │            │            │            │
      ▼            ▼            ▼            ▼
┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
│ React    │ │DOMPurify │ │rehype-   │ │react-    │
│          │ │          │ │sanitize  │ │markdown  │
│ v19.2.0  │ │ v3.3.0   │ │ v6.0.0   │ │ v10.1.0  │
└────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘
     │            │            │            │
     └────────────┴─────┬──────┴────────────┘
                        │
                        ▼
              ┌──────────────────┐
              │  Internal Deps   │
              │                  │
              │  - icons.tsx     │
              │  - types.ts      │
              │  - Tailwind CSS  │
              └──────────────────┘
```

## Build Pipeline

```
┌─────────────────────────────────────────────────────────────┐
│                     Source Files                             │
│  - SafeMarkdownLink.tsx                                      │
│  - SourceCitation.tsx                                        │
│  - DualReportDisplay.tsx                                     │
│  - ReportDisplay.tsx                                         │
│  - icons.tsx                                                 │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                 TypeScript Compiler                          │
│  - Type checking                                             │
│  - JSX transformation                                        │
│  - Emit declarations                                         │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                      Vite                                    │
│  - Bundle modules                                            │
│  - Tree shaking                                              │
│  - Minification                                              │
│  - Code splitting                                            │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                 Production Bundle                            │
│  - dist/index.html (1.11 KB)                                │
│  - dist/assets/index-*.js (434 KB → 130 KB gzipped)         │
└─────────────────────────────────────────────────────────────┘
```

## Testing Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Test Files                               │
│  - SafeMarkdownLink.test.tsx (341 lines, 40+ tests)         │
│  - SourceCitation.test.tsx (361 lines, 50+ tests)           │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────┐
│              @testing-library/react                          │
│  - render()                                                  │
│  - screen.getByRole()                                        │
│  - fireEvent()                                               │
│  - waitFor()                                                 │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                       Jest                                   │
│  - Test runner                                               │
│  - Assertions                                                │
│  - Mocking (clipboard API)                                   │
│  - Coverage reporting                                        │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                  Test Categories                             │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │   Security   │  │Accessibility │  │  Functional  │     │
│  │              │  │              │  │              │     │
│  │ - XSS tests  │  │ - ARIA       │  │ - Rendering  │     │
│  │ - Protocol   │  │ - Keyboard   │  │ - State      │     │
│  │ - Validation │  │ - Focus      │  │ - Props      │     │
│  │ - Sanitize   │  │ - Touch      │  │ - Variants   │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────┘
```

## Deployment Flow

```
┌─────────────────────────────────────────────────────────────┐
│                 Development                                  │
│  - npm run dev                                               │
│  - Hot reload                                                │
│  - Source maps                                               │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   │ npm run build
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                  Build                                       │
│  - TypeScript compilation                                    │
│  - Vite bundling                                             │
│  - Minification                                              │
│  - Tree shaking                                              │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   │ npm test
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                  Testing                                     │
│  - Unit tests                                                │
│  - Integration tests                                         │
│  - Accessibility tests                                       │
│  - Security tests                                            │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   │ Build success ✓
                   ▼
┌─────────────────────────────────────────────────────────────┐
│                Production                                    │
│  - Deploy to CDN/Server                                      │
│  - Monitor performance                                       │
│  - Track errors                                              │
└─────────────────────────────────────────────────────────────┘
```

## Performance Monitoring

```
┌─────────────────────────────────────────────────────────────┐
│                  Runtime Metrics                             │
└──────────────────┬──────────────────────────────────────────┘
                   │
      ┌────────────┼────────────┬────────────┐
      │            │            │            │
      ▼            ▼            ▼            ▼
┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
│ Initial  │ │Sanitize  │ │ Render   │ │ Paint    │
│  Load    │ │  Time    │ │  Time    │ │  Time    │
│          │ │          │ │          │ │          │
│ Bundle   │ │ <1ms     │ │ React    │ │ Browser  │
│ 130KB gz │ │ per link │ │ minimal  │ │ optimal  │
└──────────┘ └──────────┘ └──────────┘ └──────────┘
```

---

## Summary

This architecture provides:

1. **Security**: Multi-layer validation and sanitization
2. **Accessibility**: WCAG 2.1 AA compliant components
3. **Performance**: Optimized bundle size and runtime
4. **Maintainability**: Clear separation of concerns
5. **Testability**: Comprehensive test coverage
6. **Extensibility**: Component-based design for future enhancements

**All components work together to deliver secure, accessible, and performant link rendering for GoldenEye v2.**
