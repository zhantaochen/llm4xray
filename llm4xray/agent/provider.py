import os
import json
import datetime
import logging
from pathlib import Path
from anthropic import Anthropic
from google.generativeai import GenerativeModel
import google.generativeai as genai

# Define LLM provider classes
class LLMProvider:
    """Base class for LLM providers"""
    def __init__(self, system_prompt):
        self.system_prompt = system_prompt
    
    async def generate_response(self, conversation_history):
        """Generate a response based on conversation history"""
        raise NotImplementedError("Subclasses must implement this method")

class AnthropicProvider(LLMProvider):
    """Anthropic Claude provider"""
    def __init__(self, system_prompt, model="claude-3-5-haiku-20241022"):
        super().__init__(system_prompt)
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY environment variable is not set")
        self.client = Anthropic(api_key=api_key)
        self.model = model
    
    async def generate_response(self, conversation_history):
        response = self.client.messages.create(
            model=self.model,
            system=self.system_prompt,
            messages=conversation_history,
            max_tokens=1000
        )
        return response.content[0].text

class GeminiProvider(LLMProvider):
    """Google Gemini provider"""
    def __init__(self, system_prompt, model="gemini-2.0-flash"):
        super().__init__(system_prompt)
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("GOOGLE_API_KEY environment variable is not set")
        
        genai.configure(api_key=api_key)
        self.model = GenerativeModel(model)
        
    async def generate_response(self, conversation_history):
        # Convert conversation history to Gemini format
        gemini_history = []
        for message in conversation_history:
            role = "user" if message["role"] == "user" else "model"
            gemini_history.append({"role": role, "parts": [message["content"]]})
        
        # Add system prompt to the beginning for Gemini
        if gemini_history and gemini_history[0]["role"] == "user":
            # Insert system prompt as a user message before the first user message
            gemini_history.insert(0, {"role": "user", "parts": [f"System instructions: {self.system_prompt}"]})
        
        # Generate response
        response = self.model.generate_content(gemini_history)
        return response.text

# Save conversation to JSON
def save_conversation_to_json(conversation_history, file_path=None):
    """Save the conversation history to a JSON file"""
    if file_path is None:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        conversation_dir = Path(__file__).parent / "conversations"
        conversation_dir.mkdir(exist_ok=True)
        file_path = conversation_dir / f"conversation_{timestamp}.json"
    
    with open(file_path, 'w') as f:
        json.dump(conversation_history, f, indent=2)
    
    return file_path