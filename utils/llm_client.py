"""LLM Client - Ollama integration for language model interactions"""

import asyncio
import aiohttp
import json
from typing import Dict, Any, List, Optional, AsyncGenerator
import time


class OllamaClient:
    """Client for interacting with Ollama LLM API"""
    
    def __init__(self, host: str = "localhost", port: int = 11434, 
                 model: str = "llama3.2:latest", **kwargs):
        self.host = host
        self.port = port
        self.model = model
        self.base_url = f"http://{host}:{port}"
        
        # Chat parameters
        self.temperature = kwargs.get('temperature', 0.7)
        self.max_tokens = kwargs.get('max_tokens', 2048)
        self.top_p = kwargs.get('top_p', 0.9)
        self.timeout = kwargs.get('timeout', 60)
        
        # Session for connection pooling
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def __aenter__(self):
        """Async context manager entry"""
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.timeout)
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.session:
            await self.session.close()
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create session"""
        if not self.session:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.timeout)
            )
        return self.session
    
    async def generate(self, prompt: str, system_prompt: Optional[str] = None,
                      model: Optional[str] = None, **kwargs) -> str:
        """Generate text completion"""
        
        model = model or self.model
        session = await self._get_session()
        
        # Build request payload
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": kwargs.get('temperature', self.temperature),
                "num_predict": kwargs.get('max_tokens', self.max_tokens),
                "top_p": kwargs.get('top_p', self.top_p)
            }
        }
        
        if system_prompt:
            payload["system"] = system_prompt
        
        try:
            async with session.post(f"{self.base_url}/api/generate", json=payload) as response:
                if response.status == 200:
                    result = await response.json()
                    return result.get('response', '')
                else:
                    error_text = await response.text()
                    raise Exception(f"Ollama API error {response.status}: {error_text}")
        
        except asyncio.TimeoutError:
            raise Exception(f"Ollama request timed out after {self.timeout} seconds")
        except Exception as e:
            raise Exception(f"Ollama request failed: {e}")
    
    async def chat(self, messages: List[Dict[str, str]], model: Optional[str] = None,
                  **kwargs) -> str:
        """Chat completion with message history"""
        
        model = model or self.model
        session = await self._get_session()
        
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": kwargs.get('temperature', self.temperature),
                "num_predict": kwargs.get('max_tokens', self.max_tokens),
                "top_p": kwargs.get('top_p', self.top_p)
            }
        }
        
        try:
            async with session.post(f"{self.base_url}/api/chat", json=payload) as response:
                if response.status == 200:
                    result = await response.json()
                    return result.get('message', {}).get('content', '')
                else:
                    error_text = await response.text()
                    raise Exception(f"Ollama chat API error {response.status}: {error_text}")
        
        except asyncio.TimeoutError:
            raise Exception(f"Ollama chat request timed out after {self.timeout} seconds")
        except Exception as e:
            raise Exception(f"Ollama chat request failed: {e}")
    
    async def stream_generate(self, prompt: str, system_prompt: Optional[str] = None,
                             model: Optional[str] = None, **kwargs) -> AsyncGenerator[str, None]:
        """Stream text generation"""
        
        model = model or self.model
        session = await self._get_session()
        
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": kwargs.get('temperature', self.temperature),
                "num_predict": kwargs.get('max_tokens', self.max_tokens),
                "top_p": kwargs.get('top_p', self.top_p)
            }
        }
        
        if system_prompt:
            payload["system"] = system_prompt
        
        try:
            async with session.post(f"{self.base_url}/api/generate", json=payload) as response:
                if response.status == 200:
                    async for line in response.content:
                        if line:
                            try:
                                chunk = json.loads(line.decode('utf-8'))
                                if 'response' in chunk:
                                    yield chunk['response']
                                if chunk.get('done', False):
                                    break
                            except json.JSONDecodeError:
                                continue
                else:
                    error_text = await response.text()
                    raise Exception(f"Ollama stream API error {response.status}: {error_text}")
        
        except asyncio.TimeoutError:
            raise Exception(f"Ollama stream request timed out after {self.timeout} seconds")
        except Exception as e:
            raise Exception(f"Ollama stream request failed: {e}")
    
    async def embed(self, text: str, model: Optional[str] = None) -> List[float]:
        """Generate embeddings for text"""
        
        embedding_model = model or "nomic-embed-text:latest"
        session = await self._get_session()
        
        payload = {
            "model": embedding_model,
            "prompt": text
        }
        
        try:
            async with session.post(f"{self.base_url}/api/embeddings", json=payload) as response:
                if response.status == 200:
                    result = await response.json()
                    return result.get('embedding', [])
                else:
                    error_text = await response.text()
                    raise Exception(f"Ollama embeddings API error {response.status}: {error_text}")
        
        except asyncio.TimeoutError:
            raise Exception(f"Ollama embeddings request timed out after {self.timeout} seconds")
        except Exception as e:
            raise Exception(f"Ollama embeddings request failed: {e}")
    
    async def list_models(self) -> List[Dict[str, Any]]:
        """List available models"""
        
        session = await self._get_session()
        
        try:
            async with session.get(f"{self.base_url}/api/tags") as response:
                if response.status == 200:
                    result = await response.json()
                    return result.get('models', [])
                else:
                    error_text = await response.text()
                    raise Exception(f"Ollama models API error {response.status}: {error_text}")
        
        except Exception as e:
            raise Exception(f"Failed to list models: {e}")
    
    async def check_model_exists(self, model: str) -> bool:
        """Check if a model exists"""
        
        try:
            models = await self.list_models()
            model_names = [m.get('name', '') for m in models]
            return model in model_names
        except Exception:
            return False
    
    async def pull_model(self, model: str) -> bool:
        """Pull/download a model"""
        
        session = await self._get_session()
        
        payload = {"name": model}
        
        try:
            async with session.post(f"{self.base_url}/api/pull", json=payload) as response:
                if response.status == 200:
                    # Stream the pull progress
                    async for line in response.content:
                        if line:
                            try:
                                chunk = json.loads(line.decode('utf-8'))
                                if chunk.get('status') == 'success':
                                    return True
                            except json.JSONDecodeError:
                                continue
                    return True
                else:
                    return False
        
        except Exception as e:
            print(f"Failed to pull model {model}: {e}")
            return False
    
    async def health_check(self) -> bool:
        """Check if Ollama service is healthy"""
        
        session = await self._get_session()
        
        try:
            async with session.get(f"{self.base_url}/api/tags") as response:
                return response.status == 200
        except Exception:
            return False
    
    async def get_model_info(self, model: Optional[str] = None) -> Dict[str, Any]:
        """Get information about a model"""
        
        model = model or self.model
        session = await self._get_session()
        
        payload = {"name": model}
        
        try:
            async with session.post(f"{self.base_url}/api/show", json=payload) as response:
                if response.status == 200:
                    return await response.json()
                else:
                    return {}
        except Exception:
            return {}
    
    async def close(self):
        """Close the aiohttp session"""
        if self.session and not self.session.closed:
            await self.session.close()
            self.session = None


class PromptTemplate:
    """Template for building prompts with context"""
    
    def __init__(self, template: str, required_vars: List[str] = None):
        self.template = template
        self.required_vars = required_vars or []
    
    def format(self, **kwargs) -> str:
        """Format template with variables"""
        
        # Check required variables
        missing_vars = [var for var in self.required_vars if var not in kwargs]
        if missing_vars:
            raise ValueError(f"Missing required variables: {missing_vars}")
        
        try:
            return self.template.format(**kwargs)
        except KeyError as e:
            raise ValueError(f"Template variable not provided: {e}")


class MultilingualPromptManager:
    """Manages multilingual prompts for agents"""
    
    def __init__(self, prompts_config: Dict[str, Any]):
        self.prompts = prompts_config
        self.default_language = prompts_config.get('language', 'en')
    
    def get_prompt(self, agent_name: str, language: Optional[str] = None) -> str:
        """Get prompt for agent in specified language"""
        
        language = language or self.default_language
        
        agent_prompts = self.prompts.get('agents', {}).get(agent_name, {})
        
        if language in agent_prompts:
            return agent_prompts[language]
        elif self.default_language in agent_prompts:
            return agent_prompts[self.default_language]
        else:
            raise ValueError(f"No prompt found for agent {agent_name} in language {language}")
    
    def format_agent_prompt(self, agent_name: str, context: Dict[str, Any], 
                           language: Optional[str] = None) -> str:
        """Get and format agent prompt with context"""
        
        prompt_template = self.get_prompt(agent_name, language)
        
        try:
            return prompt_template.format(**context)
        except KeyError as e:
            # Return template as-is if formatting fails
            return prompt_template


async def test_ollama_connection(host: str = "localhost", port: int = 11434) -> Dict[str, Any]:
    """Test Ollama connection and return status"""
    
    async with OllamaClient(host=host, port=port) as client:
        result = {
            'connected': False,
            'models': [],
            'error': None
        }
        
        try:
            # Test basic connectivity
            healthy = await client.health_check()
            result['connected'] = healthy
            
            if healthy:
                # Get available models
                models = await client.list_models()
                result['models'] = [m.get('name', '') for m in models]
            
        except Exception as e:
            result['error'] = str(e)
        
        return result
