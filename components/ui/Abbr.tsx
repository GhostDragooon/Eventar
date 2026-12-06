import { Tip } from '@/components/ui/tooltip';

// A17 (Ivan's pick B, 2026-12-06): one place that knows what CPD and CME stand for. The dotted underline says
// "this explains itself", and the expansion shows on hover and on keyboard focus (the native title did neither).
const TERMS = {
  CPD: 'Continuing professional development',
  CME: 'Continuing medical education',
} as const;

export function Abbr({ term }: { term: keyof typeof TERMS }) {
  return (
    <Tip label={TERMS[term]}>
      <abbr tabIndex={0} className="cursor-help underline decoration-dotted underline-offset-2 outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring">
        {term}
      </abbr>
    </Tip>
  );
}
