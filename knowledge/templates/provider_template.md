# Provider template

```python
"""<Provider> adapter."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from logger import get_logger
from providers.base_provider import BaseProvider
from providers.settings import ProviderConfig

if TYPE_CHECKING:
    from processor import Publication


class MyProvider(BaseProvider):
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.logger = get_logger()

    def rewrite(self, publication: Publication, prompt: str) -> Publication:
        # call API, then:
        return replace(publication, text="...")
```
