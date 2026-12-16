import { describe, expect, it } from 'vitest';
import {
  evaluatePasswordStrength,
  extractHashtags,
  getInitials,
  isValidEmail,
} from '../utils/validation';

describe('validation and formatting utilities', () => {
  it('validates email format properly', () => {
    expect(isValidEmail('alex@postpilot.ai')).toBe(true);
    expect(isValidEmail('invalid-email')).toBe(false);
    expect(isValidEmail('user@domain')).toBe(false);
  });

  it('evaluates password strength matching backend policy', () => {
    const weak = evaluatePasswordStrength('abc');
    expect(weak.hasMinLength).toBe(false);
    expect(weak.score).toBe(0);

    const fair = evaluatePasswordStrength('password1');
    expect(fair.hasMinLength).toBe(true);
    expect(fair.hasLetter).toBe(true);
    expect(fair.hasDigit).toBe(true);
    expect(fair.score).toBe(2);

    const strong = evaluatePasswordStrength('StrongPassword123!');
    expect(strong.score).toBe(4);
    expect(strong.label).toBe('Very strong');
  });

  it('extracts unique hashtags and formats initials', () => {
    expect(extractHashtags('Hello #AI #FastAPI #AI world')).toEqual(['#AI', '#FastAPI']);
    expect(getInitials('Alice Engineer')).toBe('AE');
    expect(getInitials('PostPilot')).toBe('PO');
  });
});
