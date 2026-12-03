"""The hybrid search as a LangChain retriever, so it fits any chain or graph."""
from typing import Any

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from . import retriever
from .policies import SOURCE_TYPE


class PolicyRetriever(BaseRetriever):
    """Passages from policy documents. `slugs` limits the search to some documents."""
    slugs: Any = None
    k: int = 5
    per_source: int | None = None

    def _get_relevant_documents(self, query: str, *, run_manager: CallbackManagerForRetrieverRun) -> list[Document]:
        hits = retriever.search(query, source_types=(SOURCE_TYPE,), sources=self.slugs, limit=self.k, per_source=self.per_source)
        return [
            Document(id=str(hit.chunk.pk), page_content=hit.chunk.text, metadata={
                "slug": hit.chunk.source_id, "title": hit.chunk.title, "page": hit.chunk.page, "url": hit.chunk.url,
                "product_type": hit.chunk.product_type, "score": hit.score, "similarity": hit.similarity})
            for hit in hits
        ]
