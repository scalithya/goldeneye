/**
 * SourceCitation Component Tests
 *
 * Test cases:
 * - List variant displays numbered citations
 * - Inline variant displays comma-separated sources
 * - Narrative variant displays arrow-prefixed sources
 * - Show more/less functionality works
 * - Copy URL functionality works
 * - Respects maxVisible limit
 * - Handles empty sources array
 * - Accessibility attributes present
 * - Responsive design elements
 */

import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import { SourceCitation, Source } from '../../newdev/gemini-company-reporter (1)/components/SourceCitation';

// Mock clipboard API
Object.assign(navigator, {
  clipboard: {
    writeText: jest.fn(() => Promise.resolve()),
  },
});

const mockSources: Source[] = [
  {
    url: 'https://techcrunch.com/article1',
    title: 'TechCrunch Article 1',
    domain: 'techcrunch.com'
  },
  {
    url: 'https://techcrunch.com/article2',
    title: 'TechCrunch Article 2',
    domain: 'techcrunch.com'
  },
  {
    url: 'https://venturebeat.com/article',
    title: 'VentureBeat Article',
    domain: 'venturebeat.com',
    date: '2025-10-23'
  },
];

const manySourcesData: Source[] = Array.from({ length: 20 }, (_, i) => ({
  url: `https://example.com/article${i}`,
  title: `Article ${i + 1}`,
  domain: 'example.com'
}));

describe('SourceCitation', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  describe('List Variant', () => {
    test('renders sources in numbered list format', () => {
      render(<SourceCitation sources={mockSources} variant="list" />);

      expect(screen.getByText('Sources (3)')).toBeInTheDocument();
      expect(screen.getByText('TechCrunch Article 1')).toBeInTheDocument();
      expect(screen.getByText('TechCrunch Article 2')).toBeInTheDocument();
      expect(screen.getByText('VentureBeat Article')).toBeInTheDocument();
    });

    test('shows domain information when provided', () => {
      render(<SourceCitation sources={mockSources} variant="list" />);

      expect(screen.getByText('(techcrunch.com)')).toBeInTheDocument();
      expect(screen.getByText('(venturebeat.com)')).toBeInTheDocument();
    });

    test('shows date information when provided', () => {
      render(<SourceCitation sources={mockSources} variant="list" />);

      expect(screen.getByText('2025-10-23')).toBeInTheDocument();
    });

    test('respects maxVisible limit', () => {
      render(<SourceCitation sources={manySourcesData} variant="list" maxVisible={5} />);

      // Should show first 5 sources
      expect(screen.getByText('Article 1')).toBeInTheDocument();
      expect(screen.getByText('Article 5')).toBeInTheDocument();

      // Should not show 6th source initially
      expect(screen.queryByText('Article 6')).not.toBeInTheDocument();

      // Should show "Show all" button
      expect(screen.getByText('Show all 20 sources')).toBeInTheDocument();
    });

    test('expands to show all sources when clicking "Show all"', () => {
      render(<SourceCitation sources={manySourcesData} variant="list" maxVisible={5} />);

      const showAllButton = screen.getByText('Show all 20 sources');
      fireEvent.click(showAllButton);

      // Should now show all sources
      expect(screen.getByText('Article 6')).toBeInTheDocument();
      expect(screen.getByText('Article 20')).toBeInTheDocument();

      // Should show "Show less" button
      expect(screen.getByText('Show less')).toBeInTheDocument();
    });

    test('collapses sources when clicking "Show less"', () => {
      render(<SourceCitation sources={manySourcesData} variant="list" maxVisible={5} />);

      // Expand first
      const showAllButton = screen.getByText('Show all 20 sources');
      fireEvent.click(showAllButton);

      // Then collapse
      const showLessButton = screen.getByText('Show less');
      fireEvent.click(showLessButton);

      // Should only show first 5 again
      expect(screen.getByText('Article 5')).toBeInTheDocument();
      expect(screen.queryByText('Article 6')).not.toBeInTheDocument();
    });

    test('copy button functionality', async () => {
      render(<SourceCitation sources={mockSources} variant="list" />);

      const copyButtons = screen.getAllByText('Copy');
      fireEvent.click(copyButtons[0]);

      await waitFor(() => {
        expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
          'https://techcrunch.com/article1'
        );
      });

      // Button should show checkmark temporarily
      expect(screen.getByText('✓')).toBeInTheDocument();
    });

    test('has proper ARIA labels', () => {
      render(<SourceCitation sources={mockSources} variant="list" />);

      const region = screen.getByRole('region', { name: 'Source citations' });
      expect(region).toBeInTheDocument();

      const list = screen.getByRole('list');
      expect(list).toBeInTheDocument();
    });
  });

  describe('Inline Variant', () => {
    test('renders sources in inline comma-separated format', () => {
      render(<SourceCitation sources={mockSources} variant="inline" />);

      expect(screen.getByText('Sources:')).toBeInTheDocument();
      expect(screen.getByText('TechCrunch Article 1')).toBeInTheDocument();
      expect(screen.getByText('TechCrunch Article 2')).toBeInTheDocument();
    });

    test('uses bullet separators', () => {
      const { container } = render(
        <SourceCitation sources={mockSources} variant="inline" />
      );

      // Check for bullet separators
      const bullets = container.querySelectorAll('span[aria-hidden="true"]');
      expect(bullets.length).toBeGreaterThan(0);
    });

    test('shows +N more button when exceeding maxVisible', () => {
      render(
        <SourceCitation sources={manySourcesData} variant="inline" maxVisible={3} />
      );

      expect(screen.getByText('+17 more')).toBeInTheDocument();
    });
  });

  describe('Narrative Variant', () => {
    test('renders sources with arrow prefix', () => {
      const { container } = render(
        <SourceCitation sources={mockSources} variant="narrative" />
      );

      // Check for arrow characters
      const arrows = container.querySelectorAll('span[aria-hidden="true"]');
      expect(arrows.length).toBeGreaterThan(0);

      expect(screen.getByText('TechCrunch Article 1')).toBeInTheDocument();
    });

    test('displays dates when provided', () => {
      render(<SourceCitation sources={mockSources} variant="narrative" />);

      expect(screen.getByText('2025-10-23')).toBeInTheDocument();
    });

    test('shows +N more sources button', () => {
      render(
        <SourceCitation sources={manySourcesData} variant="narrative" maxVisible={5} />
      );

      expect(screen.getByText('+ 15 more sources')).toBeInTheDocument();
    });
  });

  describe('Empty State', () => {
    test('renders nothing when sources array is empty', () => {
      const { container } = render(<SourceCitation sources={[]} variant="list" />);

      expect(container.firstChild).toBeNull();
    });
  });

  describe('Source Titles', () => {
    test('displays URL domain when title is missing', () => {
      const sourcesWithoutTitles: Source[] = [
        { url: 'https://example.com/article' }
      ];

      render(<SourceCitation sources={sourcesWithoutTitles} variant="list" />);

      expect(screen.getByText('example.com')).toBeInTheDocument();
    });

    test('prefers title over domain when both provided', () => {
      render(<SourceCitation sources={mockSources} variant="list" />);

      // Should show title
      expect(screen.getByText('TechCrunch Article 1')).toBeInTheDocument();

      // Domain should be shown in parentheses
      expect(screen.getByText('(techcrunch.com)')).toBeInTheDocument();
    });
  });

  describe('Accessibility', () => {
    test('list variant has proper semantic structure', () => {
      render(<SourceCitation sources={mockSources} variant="list" />);

      const region = screen.getByRole('region');
      expect(region).toHaveAttribute('aria-label', 'Source citations');

      const list = screen.getByRole('list');
      expect(list).toBeInTheDocument();

      const listItems = screen.getAllByRole('listitem');
      expect(listItems).toHaveLength(3);
    });

    test('buttons have descriptive ARIA labels', () => {
      render(<SourceCitation sources={manySourcesData} variant="list" maxVisible={5} />);

      const showAllButton = screen.getByRole('button', {
        name: 'Show all 20 sources'
      });
      expect(showAllButton).toBeInTheDocument();
    });

    test('copy buttons have descriptive labels', () => {
      render(<SourceCitation sources={mockSources} variant="list" />);

      const copyButton = screen.getByRole('button', {
        name: /Copy URL for TechCrunch Article 1/
      });
      expect(copyButton).toBeInTheDocument();
    });

    test('inline variant has list role', () => {
      render(<SourceCitation sources={mockSources} variant="inline" />);

      const list = screen.getByRole('list', { name: 'Source citations' });
      expect(list).toBeInTheDocument();
    });
  });

  describe('Responsive Design', () => {
    test('copy button is hidden until hover/focus', () => {
      const { container } = render(
        <SourceCitation sources={mockSources} variant="list" />
      );

      const copyButton = container.querySelector('button');
      expect(copyButton).toHaveClass('opacity-0');
      expect(copyButton).toHaveClass('group-hover:opacity-100');
    });

    test('applies proper styling classes', () => {
      const { container } = render(
        <SourceCitation sources={mockSources} variant="list" />
      );

      const region = container.querySelector('div[role="region"]');
      expect(region).toHaveClass('border-t');
      expect(region).toHaveClass('pt-4');
    });
  });

  describe('Edge Cases', () => {
    test('handles sources with very long URLs', () => {
      const longUrlSource: Source[] = [{
        url: 'https://example.com/very/long/path/that/goes/on/and/on/article',
        title: 'Article'
      }];

      render(<SourceCitation sources={longUrlSource} variant="list" />);

      expect(screen.getByText('Article')).toBeInTheDocument();
    });

    test('handles sources with special characters in title', () => {
      const specialCharSource: Source[] = [{
        url: 'https://example.com/article',
        title: 'Article with "quotes" & <special> characters'
      }];

      render(<SourceCitation sources={specialCharSource} variant="list" />);

      expect(
        screen.getByText('Article with "quotes" & <special> characters')
      ).toBeInTheDocument();
    });

    test('handles maxVisible of 0', () => {
      render(<SourceCitation sources={mockSources} variant="list" maxVisible={0} />);

      // Should show "Show all" button immediately
      expect(screen.getByText('Show all 3 sources')).toBeInTheDocument();
    });

    test('handles maxVisible greater than sources length', () => {
      render(<SourceCitation sources={mockSources} variant="list" maxVisible={100} />);

      // Should show all sources without "Show all" button
      expect(screen.getByText('TechCrunch Article 1')).toBeInTheDocument();
      expect(screen.queryByText(/Show all/)).not.toBeInTheDocument();
    });
  });

  describe('Focus Management', () => {
    test('buttons have focus styles', () => {
      const { container } = render(
        <SourceCitation sources={manySourcesData} variant="list" maxVisible={5} />
      );

      const button = screen.getByText('Show all 20 sources');
      expect(button).toHaveClass('focus:outline-none');
      expect(button).toHaveClass('focus:ring-2');
    });

    test('copy button maintains focus state', () => {
      const { container } = render(
        <SourceCitation sources={mockSources} variant="list" />
      );

      const copyButton = container.querySelector('button[title="Copy URL"]');
      expect(copyButton).toHaveClass('focus:opacity-100');
    });
  });
});
