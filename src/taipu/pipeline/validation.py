"""Validation stage — quality control and duplicate detection."""

from __future__ import annotations

from taipu.pipeline.base import PipelineContext, PipelineStage
from taipu.utils.urls import normalize_url


class ValidationStage(PipelineStage):
    """Validate the current publication with ``QualityChecker``."""

    name = "validation"

    def process(self, context: PipelineContext) -> PipelineContext:
        publication = context.publication
        if publication is None:
            raise RuntimeError("ValidationStage: publication is missing")

        url = (
            publication.dedup_key or normalize_url(publication.url) or publication.url or ""
        ).strip()
        if not url:
            context.reject("validation: empty url")
            context.stats["rejected"] += 1
            self.logger.warning("ValidationStage: empty url")
            return context

        if url in context.batch_urls:
            context.reject("validation: duplicate url in current batch")
            context.stats["skipped"] += 1
            self.logger.warning("ValidationStage: batch duplicate %s", url)
            return context

        if context.database.is_published(url):
            context.reject("validation: already published")
            context.stats["skipped"] += 1
            self.logger.warning("ValidationStage: already published %s", url)
            return context

        report = context.quality_checker.check(
            title=publication.title,
            text=publication.text,
            source=publication.source,
        )
        context.quality_report = report
        context.extras["quality_report"] = report.to_dict()
        self.logger.info("ValidationStage: quality report %s", report.to_dict())

        if report.duplicates:
            context.reject("validation: duplicates=true")
            context.stats["skipped"] += 1
            self.logger.warning(
                "ValidationStage: duplicate content for %s (%s)",
                url,
                report.errors,
            )
            return context

        if not report.valid:
            context.reject(
                "validation: valid=false score={} errors={}".format(
                    report.score,
                    "; ".join(report.errors) if report.errors else "none",
                )
            )
            context.stats["rejected"] += 1
            self.logger.warning(
                "ValidationStage: rejected %s (%s)",
                url,
                context.reject_reason,
            )
            return context

        context.batch_urls.add(url)
        context.duplicate_detector.remember_batch_content(publication.text or "")
        context.stats["new"] += 1
        self.logger.info(
            "ValidationStage: accepted %s (score=%s uniqueness=%s)",
            url,
            report.score,
            report.uniqueness,
        )
        return context
