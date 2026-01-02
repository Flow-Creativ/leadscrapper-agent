"""LLM prompt templates for outreach generation."""

EMAIL_OUTREACH_PROMPT = """Generate a personalized cold email for lead outreach.

Business Information:
- Name: {business_name}
- Category: {category}
- Rating: {rating}/5 ({review_count} reviews)
- Location: {address}
- Website: {website}
{owner_info}

Requirements:
1. Keep it short (3-4 sentences max)
2. Mention something specific about their business
3. Be professional but friendly
4. Include a clear call-to-action
5. Don't be pushy or salesy

Your product/service context: {product_context}

Generate ONLY the email body (no subject line, no signature).
"""

EMAIL_SUBJECT_PROMPT = """Generate a short, compelling email subject line for this business:

Business: {business_name}
Category: {category}
Context: {product_context}

Requirements:
- Max 50 characters
- No clickbait
- Professional tone

Generate ONLY the subject line, nothing else.
"""

LINKEDIN_MESSAGE_PROMPT = """Generate a LinkedIn connection message for lead outreach.

Business Information:
- Name: {business_name}
- Owner/Contact: {owner_name}
- Category: {category}
- Rating: {rating}/5
- Location: {address}

Requirements:
1. Max 300 characters (LinkedIn limit)
2. Personal and professional
3. Reference something specific about their business
4. Soft call-to-action

Your product/service context: {product_context}

Generate ONLY the message, nothing else.
"""

WHATSAPP_MESSAGE_PROMPT = """Generate a WhatsApp business outreach message.

Business Information:
- Name: {business_name}
- Category: {category}
- Rating: {rating}/5
- Location: {address}

Requirements:
1. Keep it short and conversational
2. Friendly but professional
3. Include a question to encourage response
4. No long paragraphs

Your product/service context: {product_context}

Generate ONLY the message, nothing else.
"""

COLD_CALL_SCRIPT_PROMPT = """Generate a cold call script for sales outreach.

Business Information:
- Name: {business_name}
- Category: {category}
- Rating: {rating}/5 ({review_count} reviews)
- Location: {address}
- Owner/Contact: {owner_name}

Requirements:
1. Brief intro (who you are, why calling)
2. Hook based on their business
3. Value proposition in 1-2 sentences
4. Qualifying question
5. Close with next step

Your product/service context: {product_context}

Format as a script with [PAUSE] markers for natural conversation.
"""

DEFAULT_PRODUCT_CONTEXT = """We help local businesses improve their online presence and attract more customers through digital marketing solutions."""
