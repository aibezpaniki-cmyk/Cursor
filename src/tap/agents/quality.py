"""QualityAgent — quality control via existing QualityChecker."""

from __future__ import annotations

from tap.agents.base import BaseAgent
from tap.agents.context import AgentContext
from tap.agents.results import AgentResult


class QualityAgent(BaseAgent):
    """Validate the publication with ``QualityChecker`` and dedup rules."""

    name = "QualityAgent"

    def run(self, context: AgentContext) -> AgentResult:
        publication = context.publication
        assert publication is not None

        url = (publication.url or "").strip()
        if not url:
            context.abort("quality: empty url")
            context.stats["rejected"] += 1
            return self._fail(message="empty url", data={"valid": False})

        if url in context.batch_urls:
            context.abort("quality: duplicate url in current batch")
            context.stats["skipped"] += 1
            return self._ok(
                message="batch duplicate",
                data={"valid": False, "duplicates": True, "reason": "batch"},
            )

        if context.database.is_published(url):
            context.abort("quality: already published")
            context.stats["skipped"] += 1
            return self._ok(
                message="already published",
                data={"valid": False, "duplicates": True, "reason": "db"},
            )

        report = context.quality_checker.check(
            title=publication.title,
            text=publication.text,
            source=publication.source,
        )
        context.quality_report = report
        context.extras["quality_report"] = report.to_dict()
        data = report.to_dict()

        if report.duplicates:
            context.abort("quality: duplicates=true")
            context.stats["skipped"] += 1
            self.logger.warning("QualityAgent: duplicate content for %s", url)
            return self._ok(message="duplicates detected", data=data)

        if not report.valid:
            context.abort(
                f"quality: valid=false score={report.score}"
            )
            context.stats["rejected"] += 1
            self.logger.warning(
                "QualityAgent: rejected %s score=%s errors=%s",
                url,
                report.score,
                report.errors,
            )
            return self._ok(message="quality rejected", data=data)

        context.batch_urls.add(url)
        context.duplicate_detector.remember_batch_content(publication.text or "")
        context.stats["new"] += 1
        self.logger.info(
            "QualityAgent: accepted %s score=%s uniqueness=%s",
            url,
            report.score,
            report.uniqueness,
        )
        return self._ok(message="quality accepted", data=data)
