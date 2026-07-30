# AI Content Studio

См. [../knowledge/content_studio/README.md](../knowledge/content_studio/README.md)

```mermaid
flowchart TD
  Pub[Publication] --> CM[ContentManager]
  CM --> PA[PlatformAdapter]
  CM --> SA[StyleAdapter]
  CM --> HG[HeadlineGenerator]
  CM --> HT[HashtagGenerator]
  CM --> CTA[CTAGenerator]
  CM --> IMG[ImagePromptGenerator]
  CM --> SEO[SEOOptimizer]
  CM --> QO[QualityOptimizer]
  CM --> CAL[ContentCalendar]
  PA --> VER[ContentVersion per platform]
  SA --> VER
  HG --> VER
  HT --> VER
  CTA --> VER
  IMG --> VER
  SEO --> VER
  QO --> VER
  VER --> PKG[StudioPackage]
  CAL --> PKG
  PKG --> META[publication.metadata.content_studio]
  PKG --> AN[Analytics Content Studio]
```
