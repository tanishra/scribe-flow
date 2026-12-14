import httpx
from fastapi import HTTPException

from ..services.logging_service import logger


class LinkedInAPI:
    async def get_user_urn(self, access_token: str) -> str:
        """Automatically fetches the user's URN (Person ID) using the access token."""
        # Endpoint options
        url_openid = "https://api.linkedin.com/v2/userinfo"
        url_legacy = "https://api.linkedin.com/v2/me"
        
        # We send the version header on EVERYTHING to avoid "NO_VERSION" errors
        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "Accept": "application/json",
        }
        
        async with httpx.AsyncClient() as client:
            # Attempt 1: Modern OpenID Connect
            try:
                response = await client.get(url_openid, headers=headers)
                if response.status_code == 200:
                    data = response.json()
                    logger.info("LinkedIn ID found via OpenID endpoint.")
                    return data.get("sub")
                else:
                    logger.warning(f"OpenID failed ({response.status_code}): {response.text}")
            except Exception as e:
                logger.warning(f"OpenID fetch error: {e}")

            # Attempt 2: Legacy /me
            try:
                response = await client.get(url_legacy, headers=headers)
                if response.status_code == 200:
                    data = response.json()
                    logger.info("LinkedIn ID found via legacy /me.")
                    return data.get("id")
                else:
                    logger.warning(f"Legacy /me failed ({response.status_code}): {response.text}")
            except Exception as e:
                logger.warning(f"Legacy /me error: {e}")

            # If all failed
            logger.error("All LinkedIn ID fetch attempts failed. Scopes missing.")
            raise HTTPException(
                status_code=403, 
                detail="PERMISSION DENIED: Your LinkedIn Token is missing 'openid' or 'profile' scopes. Please enable 'Sign In with LinkedIn using OpenID Connect' in your LinkedIn App Products tab."
            )

    async def publish_post(
        self,
        access_token: str,
        person_urn: str,
        text: str,
        article_url: str,
        title: str,
    ):
        """Publishes a post to LinkedIn using the UGC (User Generated Content) API."""
        url = "https://api.linkedin.com/v2/ugcPosts"
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0"
        }
        
        post_data = {
            "author": f"urn:li:person:{person_urn.replace('urn:li:person:', '')}",
            "lifecycleState": "PUBLISHED",
            "specificContent": {
                "com.linkedin.ugc.ShareContent": {
                    "shareCommentary": {
                        "text": text
                    },
                    "shareMediaCategory": "ARTICLE",
                    "media": [
                        {
                            "status": "READY",
                            "description": {
                                "text": "Read the full technical deep-dive on AuthoGraph AI."
                            },
                            "originalUrl": article_url,
                            "title": {
                                "text": title
                            }
                        }
                    ]
                }
            },
            "visibility": {
                "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"
            }
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, headers=headers, json=post_data)
            
            if response.status_code != 201:
                logger.error(f"LinkedIn Publish Failed: {response.text}")
                raise Exception(f"LinkedIn API Error: {response.json().get('message', 'Unknown error')}")
            
            # The API doesn't return a direct link easily, but we can return success
            return {"status": "success", "urn": response.json().get("id")}


linkedin_api = LinkedInAPI()
