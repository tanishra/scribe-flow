from langchain_core.messages import HumanMessage, SystemMessage

from ..domain.llm_roles import llm_role
from ..ports.llm import LLM


class LinkedInService:
    def __init__(self, llm: LLM):
        self.llm = llm

    async def generate_teaser(self, blog_content: str, blog_title: str) -> str:
        """Uses AI to transform a markdown blog into a viral LinkedIn teaser."""
        llm = self.llm
        
        prompt = f"""
        You are a world-class social media strategist and ghostwriter for top tech influencers.
        
        TASK:
        Transform the following technical blog into an ATTENTION-GRABBING, high-conversion LinkedIn post.
        
        BLOG TITLE: {blog_title}
        BLOG CONTENT (Markdown):
        {blog_content[:4000]} # Truncate to save context
        
        CONSTRAINTS & STYLE (STRICT):
        1. HOOK: Start with a powerful first line that stops the scroll (curiosity, controversial take, or a massive benefit).
        2. FORMAT: Use short paragraphs (1-2 sentences max). 
        3. LISTS: Use bullet points or emojis for readability.
        4. VALUE: Highlight 3 key takeaways from the blog.
        5. CALL TO ACTION: Tell them to read the full story at the link below.
        6. NO HASHTAG OVERLOAD: Use exactly 3-5 relevant technical/professional hashtags at the end.
        7. EMOJIS: Use them strategically to guide the eye, but keep it professional.
        8. CRITICAL - NO MARKDOWN: LinkedIn API does not support bold or italic markdown. 
           - NEVER use asterisks (**) or underscores (__). 
           - NEVER use symbols like # for headers inside the post.
           - Use ALL CAPS for emphasis if absolutely necessary (e.g., HUGE WIN instead of **huge win**).
        
        The teaser must be enticing enough that people feel they HAVE to click the link to see the full implementation.
        
        OUTPUT ONLY THE PLAIN TEXT CONTENT.
        """
        
        messages = [
            SystemMessage(content="You are a LinkedIn Growth Expert. You write viral technical posts in PLAIN TEXT ONLY."),
            HumanMessage(content=prompt)
        ]
        
        with llm_role("teaser"):
            response = await llm.ainvoke(messages)
        return response.content
