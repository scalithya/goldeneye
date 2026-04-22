# Design Document

## Overview

This design implements comprehensive logging for all Gemini API interactions in the GoldenEye v2 backend. The solution uses Python's standard logging module with structured logging patterns to capture API calls, responses, timing metrics, and errors across all methods in the GeminiService class.

## Architecture

### Logging Infrastructure
- **Logger Instance**: Dedicated logger for `app.services.gemini_service` with configurable levels
- **Log Formatting**: Structured format including timestamps, request IDs, and contextual information
- **Request Correlation**: UUID-based request tracking for correlating requests with responses
- **Performance Metrics**: Timing decorators to measure API call duration and throughput

### Integration Points
- **GeminiService Class**: All existing methods enhanced with logging decorators and instrumentation
- **Configuration System**: Leverages existing `settings.LOG_LEVEL` for controlling verbosity
- **Error Handling**: Enhanced exception handling with detailed logging before re-raising

## Components and Interfaces

### 1. Logging Decorator
```python
@log_gemini_api_call
def method_name(self, ...):
    # Existing method implementation
```

**Responsibilities:**
- Generate unique request IDs
- Log method entry with parameters
- Measure execution time
- Log successful responses
- Log errors with full context

### 2. Enhanced GeminiService Methods

**research_company_with_grounding()**
- Log grounding tool configuration
- Log search query and parameters
- Log grounding sources extraction
- Log URL resolution process

**generate_onepager_report()**
- Log report generation parameters
- Log prompt construction
- Log response parsing and formatting

**generate_program_impact_report()**
- Log before/after event analysis
- Log metrics calculation
- Log report structure generation

**score_event()**
- Log event scoring criteria
- Log score calculation logic
- Log fallback scoring decisions

### 3. Logging Utilities

**Request/Response Sanitization**
- Truncate large payloads (>1000 chars) with ellipsis
- Preserve JSON structure in logs
- Mask sensitive information (API keys, personal data)

**Performance Tracking**
- Start/end timestamps
- Token usage metrics
- Rate limiting information
- API quota consumption

## Data Models

### Log Entry Structure
```python
{
    "timestamp": "2024-01-15T10:30:45.123Z",
    "level": "INFO",
    "logger": "app.services.gemini_service",
    "request_id": "req_abc123",
    "method": "research_company_with_grounding",
    "event": "api_call_start",
    "model": "gemini-2.5-flash",
    "company_name": "TechCorp",
    "config": {
        "temperature": 0.2,
        "tools": ["google_search"]
    }
}
```

### Response Log Structure
```python
{
    "timestamp": "2024-01-15T10:30:47.456Z",
    "level": "INFO",
    "logger": "app.services.gemini_service",
    "request_id": "req_abc123",
    "method": "research_company_with_grounding",
    "event": "api_call_complete",
    "duration_ms": 2333,
    "response_size": 1024,
    "events_found": 5,
    "sources_count": 12,
    "tokens_used": 1500
}
```

## Error Handling

### Exception Logging Strategy
1. **Capture Context**: Log original request parameters when errors occur
2. **Error Classification**: Distinguish between API errors, parsing errors, and network issues
3. **Retry Logic**: Log retry attempts with backoff timing
4. **Fallback Behavior**: Log when default values or fallback logic is used

### Error Log Format
```python
{
    "timestamp": "2024-01-15T10:30:50.789Z",
    "level": "ERROR",
    "logger": "app.services.gemini_service",
    "request_id": "req_abc123",
    "method": "research_company_with_grounding",
    "event": "api_call_error",
    "error_type": "JSONDecodeError",
    "error_message": "Failed to parse response as JSON",
    "raw_response": "Invalid JSON content...",
    "company_name": "TechCorp"
}
```

## Testing Strategy

### Unit Tests
- Mock Gemini API responses to test logging behavior
- Verify log entries are created with correct structure
- Test error logging scenarios
- Validate request ID correlation

### Integration Tests
- Test logging with real API calls in development
- Verify log output format and completeness
- Test performance impact of logging overhead
- Validate log level configuration behavior

### Log Analysis Tests
- Parse generated logs to verify structure
- Test log aggregation and filtering
- Verify sensitive data is properly masked
- Test log rotation and retention

## Implementation Approach

### Phase 1: Core Logging Infrastructure
1. Create logging decorator with request ID generation
2. Implement basic request/response logging
3. Add timing metrics collection
4. Configure logger with appropriate formatting

### Phase 2: Method Enhancement
1. Apply logging decorator to all GeminiService methods
2. Add method-specific context logging
3. Implement response parsing and source extraction logging
4. Add error handling improvements

### Phase 3: Configuration and Optimization
1. Add configurable log levels and formatting
2. Implement payload truncation and sanitization
3. Add performance monitoring and metrics
4. Optimize logging overhead for production use

## Configuration Options

### Environment Variables
- `LOG_LEVEL`: Controls overall logging verbosity (DEBUG, INFO, WARNING, ERROR)
- `GEMINI_LOG_REQUESTS`: Enable/disable request payload logging (default: true)
- `GEMINI_LOG_RESPONSES`: Enable/disable response payload logging (default: true)
- `GEMINI_LOG_MAX_LENGTH`: Maximum length for logged payloads (default: 1000)

### Log Levels
- **DEBUG**: Full request/response payloads, detailed timing, all metadata
- **INFO**: Method calls, basic timing, response summaries, source counts
- **WARNING**: Unusual conditions, fallback usage, rate limiting
- **ERROR**: API failures, parsing errors, network issues