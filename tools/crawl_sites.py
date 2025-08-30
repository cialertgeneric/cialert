import asyncio
from crawl4ai import AsyncWebCrawler

async def crawlurls(urls):
    # Create an instance of AsyncWebCrawler
    async with AsyncWebCrawler() as crawler:
        markdowns = []
        # Run the crawler on a URL
        for url in urls:
            result = await crawler.arun(url=url)
            markdowns.append(result.markdown)

            # Print the extracted content
            print(result.markdown)
    return markdowns

asyncio.run(crawlurls(['https://inovis.global/INOVIS-competitive-intelligence-services.html#competitor-investigation']))
