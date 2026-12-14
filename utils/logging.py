"""Logging Module - Centralized logging configuration"""

import logging
import logging.handlers
import os
from typing import Dict, Any
from pathlib import Path


def setup_logging(config: Dict[str, Any]) -> logging.Logger:
    """Setup centralized logging configuration"""
    
    # Get configuration
    log_level = config.get('level', 'INFO').upper()
    log_format = config.get('format', '%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    log_file = config.get('file', 'logs/mtg_commander.log')
    max_file_size = config.get('max_file_size', '10MB')
    backup_count = config.get('backup_count', 5)
    agent_specific = config.get('agent_specific', True)
    
    # Create logs directory if it doesn't exist
    log_dir = Path(log_file).parent
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level))
    
    # Clear existing handlers
    root_logger.handlers.clear()
    
    # Create formatter
    formatter = logging.Formatter(log_format)
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, log_level))
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # File handler with rotation
    max_bytes = _parse_size(max_file_size)
    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding='utf-8'
    )
    file_handler.setLevel(getattr(logging, log_level))
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)
    
    # Create main logger
    logger = logging.getLogger('mtg_commander')
    logger.info(f"Logging initialized - Level: {log_level}, File: {log_file}")
    
    return logger


def get_agent_logger(agent_name: str, parent_logger: logging.Logger = None) -> logging.Logger:
    """Get a logger for a specific agent"""
    
    if parent_logger:
        logger_name = f"{parent_logger.name}.{agent_name}"
    else:
        logger_name = f"mtg_commander.{agent_name}"
    
    logger = logging.getLogger(logger_name)
    
    # Add agent-specific context
    logger = AgentLoggerAdapter(logger, {'agent': agent_name})
    
    return logger


class AgentLoggerAdapter(logging.LoggerAdapter):
    """Logger adapter that adds agent context to log messages"""
    
    def process(self, msg, kwargs):
        """Add agent context to log messages"""
        agent_name = self.extra.get('agent', 'unknown')
        return f"[{agent_name}] {msg}", kwargs


class WorkflowLogger:
    """Specialized logger for workflow tracking"""
    
    def __init__(self, base_logger: logging.Logger, workflow_id: str):
        self.base_logger = base_logger
        self.workflow_id = workflow_id
        self.agent_logs = {}
    
    def log_workflow_start(self, request: Dict[str, Any]):
        """Log workflow start"""
        self.base_logger.info(
            f"Workflow {self.workflow_id} started - "
            f"Colors: {request.get('colors')}, "
            f"Strategy: {request.get('strategy')}, "
            f"Budget: {request.get('budget', 'No limit')}"
        )
    
    def log_workflow_end(self, success: bool, execution_time: float):
        """Log workflow completion"""
        status = "completed" if success else "failed"
        self.base_logger.info(
            f"Workflow {self.workflow_id} {status} in {execution_time:.2f} seconds"
        )
    
    def log_agent_start(self, agent_name: str):
        """Log agent execution start"""
        self.base_logger.info(f"Workflow {self.workflow_id} - Starting agent: {agent_name}")
        self.agent_logs[agent_name] = {'start_time': None, 'end_time': None, 'success': None}
    
    def log_agent_end(self, agent_name: str, success: bool, execution_time: float):
        """Log agent execution end"""
        status = "completed" if success else "failed"
        self.base_logger.info(
            f"Workflow {self.workflow_id} - Agent {agent_name} {status} "
            f"in {execution_time:.2f} seconds"
        )
        
        if agent_name in self.agent_logs:
            self.agent_logs[agent_name].update({
                'success': success,
                'execution_time': execution_time
            })
    
    def log_agent_error(self, agent_name: str, error: str):
        """Log agent error"""
        self.base_logger.error(
            f"Workflow {self.workflow_id} - Agent {agent_name} error: {error}"
        )
    
    def get_summary(self) -> Dict[str, Any]:
        """Get workflow execution summary"""
        return {
            'workflow_id': self.workflow_id,
            'agent_logs': self.agent_logs
        }


def _parse_size(size_str: str) -> int:
    """Parse size string like '10MB' to bytes"""
    size_str = size_str.upper()
    
    if size_str.endswith('KB'):
        return int(size_str[:-2]) * 1024
    elif size_str.endswith('MB'):
        return int(size_str[:-2]) * 1024 * 1024
    elif size_str.endswith('GB'):
        return int(size_str[:-2]) * 1024 * 1024 * 1024
    else:
        # Assume bytes
        return int(size_str)


class PerformanceLogger:
    """Logger for performance metrics"""
    
    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self.metrics = {}
    
    def log_timing(self, operation: str, duration: float):
        """Log operation timing"""
        self.logger.debug(f"Performance - {operation}: {duration:.3f}s")
        
        if operation not in self.metrics:
            self.metrics[operation] = []
        self.metrics[operation].append(duration)
    
    def log_memory_usage(self, operation: str, memory_mb: float):
        """Log memory usage"""
        self.logger.debug(f"Memory - {operation}: {memory_mb:.2f}MB")
    
    def log_database_query(self, query_type: str, duration: float, rows: int = None):
        """Log database query performance"""
        msg = f"DB Query - {query_type}: {duration:.3f}s"
        if rows is not None:
            msg += f", {rows} rows"
        self.logger.debug(msg)
    
    def log_llm_request(self, model: str, tokens: int, duration: float):
        """Log LLM request performance"""
        self.logger.debug(
            f"LLM Request - {model}: {duration:.3f}s, {tokens} tokens"
        )
    
    def get_summary(self) -> Dict[str, Any]:
        """Get performance summary"""
        summary = {}
        
        for operation, timings in self.metrics.items():
            summary[operation] = {
                'count': len(timings),
                'total_time': sum(timings),
                'avg_time': sum(timings) / len(timings),
                'min_time': min(timings),
                'max_time': max(timings)
            }
        
        return summary


def log_deck_generation_metrics(logger: logging.Logger, deck_data: Dict[str, Any]):
    """Log deck generation metrics"""
    
    metrics = {
        'total_cards': deck_data.get('total_cards', 0),
        'estimated_price': deck_data.get('estimated_price', 0),
        'commander': deck_data.get('commander', {}).get('name', 'Unknown'),
        'strategy': deck_data.get('strategy', 'Unknown'),
        'colors': deck_data.get('colors', 'Unknown'),
        'power_level': deck_data.get('power_level', 'Unknown')
    }
    
    logger.info(f"Deck Generated - {metrics}")


def setup_debug_logging():
    """Setup debug-level logging for development"""
    
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s',
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler('debug.log', encoding='utf-8')
        ]
    )
    
    # Reduce noise from external libraries
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    logging.getLogger('asyncpg').setLevel(logging.INFO)
