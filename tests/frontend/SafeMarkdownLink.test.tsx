/**
 * SafeMarkdownLink Component Tests
 *
 * Test cases:
 * - Valid http/https URLs render correctly
 * - Invalid protocols rejected (javascript:, data:, etc.)
 * - XSS attempts blocked
 * - External links open in new tab with proper rel attributes
 * - HTTPS indicator shown for secure links
 * - HTTP warning shown for insecure links
 * - Invalid URLs show warning icon
 * - Accessibility attributes present (ARIA labels)
 * - Mobile touch targets meet 44px minimum
 */

import React from 'react';
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import { SafeMarkdownLink, isValidURL, extractDomain } from '../../newdev/gemini-company-reporter (1)/components/SafeMarkdownLink';

describe('SafeMarkdownLink', () => {
  describe('URL Validation', () => {
    test('renders valid HTTPS URL correctly', () => {
      render(
        <SafeMarkdownLink href="https://example.com">
          Example Link
        </SafeMarkdownLink>
      );

      const link = screen.getByRole('link');
      expect(link).toBeInTheDocument();
      expect(link).toHaveAttribute('href', 'https://example.com');
      expect(link).toHaveTextContent('Example Link');
    });

    test('renders valid HTTP URL with warning', () => {
      render(
        <SafeMarkdownLink href="http://example.com">
          Example Link
        </SafeMarkdownLink>
      );

      const link = screen.getByRole('link');
      expect(link).toBeInTheDocument();
      expect(link).toHaveAttribute('href', 'http://example.com');

      // Should show shield icon for HTTP
      const svg = link.querySelector('svg');
      expect(svg).toBeInTheDocument();
    });

    test('rejects javascript: protocol', () => {
      render(
        <SafeMarkdownLink href="javascript:alert('XSS')">
          Malicious Link
        </SafeMarkdownLink>
      );

      // Should render as span with warning, not a link
      const link = screen.queryByRole('link');
      expect(link).not.toBeInTheDocument();

      const warning = screen.getByRole('alert');
      expect(warning).toBeInTheDocument();
      expect(warning).toHaveTextContent('Malicious Link');
    });

    test('rejects data: protocol', () => {
      render(
        <SafeMarkdownLink href="data:text/html,<script>alert('XSS')</script>">
          Data URL
        </SafeMarkdownLink>
      );

      const link = screen.queryByRole('link');
      expect(link).not.toBeInTheDocument();

      const warning = screen.getByRole('alert');
      expect(warning).toBeInTheDocument();
    });

    test('rejects file: protocol', () => {
      render(
        <SafeMarkdownLink href="file:///etc/passwd">
          File Link
        </SafeMarkdownLink>
      );

      const link = screen.queryByRole('link');
      expect(link).not.toBeInTheDocument();
    });

    test('handles malformed URLs', () => {
      render(
        <SafeMarkdownLink href="not a url">
          Invalid URL
        </SafeMarkdownLink>
      );

      const link = screen.queryByRole('link');
      expect(link).not.toBeInTheDocument();

      const warning = screen.getByRole('alert');
      expect(warning).toBeInTheDocument();
    });
  });

  describe('XSS Prevention', () => {
    test('sanitizes HTML in href attribute', () => {
      render(
        <SafeMarkdownLink href="https://example.com<script>alert('xss')</script>">
          Link
        </SafeMarkdownLink>
      );

      const link = screen.queryByRole('link');
      if (link) {
        const href = link.getAttribute('href') || '';
        expect(href).not.toContain('<script>');
        expect(href).not.toContain('alert');
      }
    });

    test('escapes onclick handlers in URL', () => {
      render(
        <SafeMarkdownLink href="https://example.com\" onclick=\"alert('xss')">
          Link
        </SafeMarkdownLink>
      );

      const link = screen.queryByRole('link');
      if (link) {
        expect(link).not.toHaveAttribute('onclick');
      }
    });
  });

  describe('External Links', () => {
    test('external links have target="_blank"', () => {
      render(
        <SafeMarkdownLink href="https://external.com">
          External
        </SafeMarkdownLink>
      );

      const link = screen.getByRole('link');
      expect(link).toHaveAttribute('target', '_blank');
    });

    test('external links have rel="noopener noreferrer"', () => {
      render(
        <SafeMarkdownLink href="https://external.com">
          External
        </SafeMarkdownLink>
      );

      const link = screen.getByRole('link');
      expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    });

    test('external links show external link icon', () => {
      const { container } = render(
        <SafeMarkdownLink href="https://external.com">
          External
        </SafeMarkdownLink>
      );

      // Check for SVG icon
      const icons = container.querySelectorAll('svg');
      expect(icons.length).toBeGreaterThan(0);
    });
  });

  describe('Accessibility', () => {
    test('has proper ARIA label for external links', () => {
      render(
        <SafeMarkdownLink href="https://example.com">
          Example
        </SafeMarkdownLink>
      );

      const link = screen.getByRole('link');
      const ariaLabel = link.getAttribute('aria-label');
      expect(ariaLabel).toContain('opens in new window');
    });

    test('has proper ARIA label for HTTP links', () => {
      render(
        <SafeMarkdownLink href="http://example.com">
          Example
        </SafeMarkdownLink>
      );

      const link = screen.getByRole('link');
      const ariaLabel = link.getAttribute('aria-label');
      expect(ariaLabel).toContain('unencrypted connection');
    });

    test('has focus ring styles', () => {
      const { container } = render(
        <SafeMarkdownLink href="https://example.com">
          Example
        </SafeMarkdownLink>
      );

      const link = container.querySelector('a');
      expect(link).toHaveClass('focus:outline-none');
      expect(link).toHaveClass('focus:ring-2');
    });

    test('has minimum touch target size on mobile', () => {
      const { container } = render(
        <SafeMarkdownLink href="https://example.com">
          Example
        </SafeMarkdownLink>
      );

      const link = container.querySelector('a');
      expect(link).toHaveClass('min-h-[44px]');
      expect(link).toHaveClass('min-w-[44px]');
    });

    test('invalid URLs have alert role', () => {
      render(
        <SafeMarkdownLink href="invalid">
          Invalid
        </SafeMarkdownLink>
      );

      const warning = screen.getByRole('alert');
      expect(warning).toBeInTheDocument();
      expect(warning).toHaveAttribute('aria-live', 'polite');
    });
  });

  describe('Security Indicators', () => {
    test('HTTPS links do not show shield icon', () => {
      const { container } = render(
        <SafeMarkdownLink href="https://secure.com">
          Secure
        </SafeMarkdownLink>
      );

      // Should only have external link icon, not shield
      const link = container.querySelector('a');
      const icons = link?.querySelectorAll('svg') || [];

      // Filter out the external link icon to check for shield
      const hasShield = Array.from(icons).some(svg =>
        svg.getAttribute('title') === 'Unencrypted connection (HTTP)'
      );
      expect(hasShield).toBe(false);
    });

    test('HTTP links show shield icon', () => {
      const { container } = render(
        <SafeMarkdownLink href="http://insecure.com">
          Insecure
        </SafeMarkdownLink>
      );

      const link = container.querySelector('a');
      const icons = link?.querySelectorAll('svg') || [];

      const hasShield = Array.from(icons).some(svg =>
        svg.getAttribute('title') === 'Unencrypted connection (HTTP)'
      );
      expect(hasShield).toBe(true);
    });
  });

  describe('Helper Functions', () => {
    describe('isValidURL', () => {
      test('validates HTTPS URLs', () => {
        expect(isValidURL('https://example.com')).toBe(true);
      });

      test('validates HTTP URLs', () => {
        expect(isValidURL('http://example.com')).toBe(true);
      });

      test('rejects javascript: protocol', () => {
        expect(isValidURL('javascript:alert(1)')).toBe(false);
      });

      test('rejects data: protocol', () => {
        expect(isValidURL('data:text/html,test')).toBe(false);
      });

      test('rejects malformed URLs', () => {
        expect(isValidURL('not a url')).toBe(false);
      });
    });

    describe('extractDomain', () => {
      test('extracts domain from HTTPS URL', () => {
        expect(extractDomain('https://example.com/path')).toBe('example.com');
      });

      test('extracts domain from HTTP URL', () => {
        expect(extractDomain('http://example.com/path')).toBe('example.com');
      });

      test('returns original string for invalid URLs', () => {
        expect(extractDomain('not a url')).toBe('not a url');
      });
    });
  });

  describe('Custom Styling', () => {
    test('applies custom className', () => {
      const { container } = render(
        <SafeMarkdownLink href="https://example.com" className="custom-class">
          Link
        </SafeMarkdownLink>
      );

      const link = container.querySelector('a');
      expect(link).toHaveClass('custom-class');
    });

    test('applies custom title', () => {
      render(
        <SafeMarkdownLink href="https://example.com" title="Custom Title">
          Link
        </SafeMarkdownLink>
      );

      const link = screen.getByRole('link');
      expect(link).toHaveAttribute('title', 'Custom Title');
    });
  });

  describe('Children Handling', () => {
    test('renders children content', () => {
      render(
        <SafeMarkdownLink href="https://example.com">
          <strong>Bold Link</strong>
        </SafeMarkdownLink>
      );

      const link = screen.getByRole('link');
      expect(link).toContainHTML('<strong>Bold Link</strong>');
    });

    test('shows URL if no children provided', () => {
      render(
        <SafeMarkdownLink href="https://example.com">
        </SafeMarkdownLink>
      );

      const link = screen.getByRole('link');
      expect(link).toHaveTextContent('https://example.com');
    });
  });
});
