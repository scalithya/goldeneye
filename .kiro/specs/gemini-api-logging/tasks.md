# Implementation Plan

- [ ] 1. Create logging infrastructure and utilities
  - Create logging decorator with request ID generation and timing metrics
  - Implement payload sanitization and truncation utilities
  - Set up structured logging format for Gemini API calls
  - _Requirements: 1.1, 1.3, 2.5, 4.3_

- [x] 2. Enhance configuration system for logging control
  - Add Gemini-specific logging configuration options to settings
  - Implement log level filtering and payload size limits
  - Add environment variable support for logging customization
  - _Requirements: 4.1, 4.2, 4.4, 4.5_

- [x] 3. Implement comprehensive logging for research_company_with_grounding method
  - Add request logging with company parameters and grounding configuration
  - Log API response parsing and JSON extraction process
  - Log grounding sources extraction and URL resolution
  - Add error logging for API failures and JSON parsing errors
  - _Requirements: 1.1, 1.4, 2.1, 2.2, 3.1, 3.3_

- [x] 4. Implement logging for report generation methods
  - Add logging to generate_onepager_report method with prompt and response tracking
  - Add logging to generate_program_impact_report method with analysis parameters
  - Log response content and formatting processes
  - _Requirements: 1.1, 1.4, 2.1, 2.4_

- [-] 5. Implement logging for score_event method
  - Add request logging with event data and scoring criteria
  - Log score calculation and fallback logic
  - Add error handling for score parsing failures
  - _Requirements: 1.1, 1.4, 2.1, 3.1_

- [ ] 6. Add performance monitoring and metrics collection
  - Implement timing metrics for all API calls
  - Add token usage tracking and rate limiting information
  - Log response size and processing metrics
  - _Requirements: 2.4, 1.2_

- [ ]* 7. Create unit tests for logging functionality
  - Write tests for logging decorator behavior
  - Test payload sanitization and truncation
  - Test error logging scenarios with mocked API failures
  - _Requirements: 1.1, 2.1, 3.1_

- [ ] 8. Initialize logging in GeminiService constructor
  - Add logger initialization to GeminiService.__init__ method
  - Configure logger to use app.services.gemini_service namespace
  - Ensure logging respects existing LOG_LEVEL configuration from settings
  - _Requirements: 4.5, 1.5_

- [x] 9. Verify original functionality remains intact after logging implementation
  - Test that all existing GeminiService methods work correctly with logging enabled
  - Verify that report generation methods produce the same output as before
  - Ensure that async/await changes don't break existing functionality
  - Test with logging disabled to ensure no performance impact
  - _Requirements: 1.1, 2.1, 3.1, 4.1_

- [ ] 10. **CRITICAL: Codebase Versioning Cleanup**
  - **Problem**: Multiple versioning systems (v1/v2 routes, services, models) making codebase unmaintainable
  - **Impact**: Duplicate endpoints, conflicting logic, debugging complexity, maintenance overhead
  - **Action Items**:
    - [ ] Audit all v1/v2 endpoints and identify which are actually being used by frontend
    - [ ] Consolidate report services - eliminate duplicate ReportService vs ReportServiceV2
    - [ ] Remove unused v2 routes with `/v2` prefix that aren't being called
    - [ ] Standardize on single response format (either StandardReportResponse or legacy)
    - [ ] Update frontend to use consistent API endpoints
    - [ ] Remove duplicate model definitions and generators
    - [ ] Create migration plan to single unified API version
  - **Priority**: HIGH - blocking maintainability and debugging
  - _Requirements: Code maintainability, debugging efficiency, development velocity_
