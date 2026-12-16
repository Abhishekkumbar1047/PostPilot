import React from 'react';

interface PostPilotLogoProps {
  size?: 'sm' | 'md' | 'lg';
  showWordmark?: boolean;
  className?: string;
}

const sizeMap = {
  sm: 'h-7 w-7',
  md: 'h-9 w-9',
  lg: 'h-11 w-11',
} as const;

export const PostPilotLogo: React.FC<PostPilotLogoProps> = ({
  size = 'md',
  showWordmark = true,
  className = '',
}) => {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg
        className={`${sizeMap[size]} shrink-0`}
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <rect width="36" height="36" rx="10" fill="#4F46E5" />
        <path
          d="M10 25L15.5 11H21C24 11 26 12.8 26 15.5C26 18.2 24 20 21 20H16.2L14.2 25H10Z"
          fill="white"
        />
        <circle cx="25.5" cy="24.5" r="3" fill="#A5B4FC" />
      </svg>
      {showWordmark && (
        <span className="font-semibold tracking-tight text-slate-900 text-lg leading-none">
          PostPilot <span className="text-brand-600">AI</span>
        </span>
      )}
    </span>
  );
};
