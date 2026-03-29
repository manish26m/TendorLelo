"""
Elasticsearch async connection.
"""
import logging
from elasticsearch import AsyncElasticsearch
from config import settings

logger = logging.getLogger(__name__)

_es_client: AsyncElasticsearch | None = None


async def connect_es():
    global _es_client
    _es_client = AsyncElasticsearch(
        settings.ELASTICSEARCH_URL,
        request_timeout=30,
        max_retries=3,
        retry_on_timeout=True,
    )
    
    # Check if indices exist; if not, create them with basic mappings
    try:
        if not await _es_client.indices.exists(index=settings.ELASTICSEARCH_INDEX_TENDERS):
            await _es_client.indices.create(
                index=settings.ELASTICSEARCH_INDEX_TENDERS,
                body={
                    "mappings": {
                        "properties": {
                            "tender_id": {"type": "keyword"},
                            "title": {"type": "text", "analyzer": "standard"},
                            "authority": {"type": "text"},
                            "eligibility": {"type": "text"},
                            "keywords": {"type": "keyword"},
                            "opportunity_score": {"type": "float"},
                        }
                    }
                }
            )
            logger.info(f"Created ES index: {settings.ELASTICSEARCH_INDEX_TENDERS}")
            
        if not await _es_client.indices.exists(index=settings.ELASTICSEARCH_INDEX_VENDORS):
            await _es_client.indices.create(
                index=settings.ELASTICSEARCH_INDEX_VENDORS,
                body={
                    "mappings": {
                        "properties": {
                            "vendor_id": {"type": "keyword"},
                            "company_name": {"type": "text"},
                            "sectors": {"type": "keyword"},
                            "services": {"type": "text"},
                            "capability_keywords": {"type": "keyword"}
                        }
                    }
                }
            )
            logger.info(f"Created ES index: {settings.ELASTICSEARCH_INDEX_VENDORS}")
            
    except Exception as e:
        logger.warning(f"Failed to initialize ES indices: {e}")


async def close_es():
    global _es_client
    if _es_client:
        await _es_client.close()


def get_es() -> AsyncElasticsearch:
    if _es_client is None:
        raise RuntimeError("Elasticsearch not connected. Call connect_es() first.")
    return _es_client
