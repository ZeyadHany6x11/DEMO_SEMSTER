import { ExternalLink, Globe } from "lucide-react";
import type { StudyArtifact } from "@/lib/study-agent/types";
import { StudyBadge } from "./shared";

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function StudyCourseResultsCard({ artifact }: { artifact: StudyArtifact }) {
  const results = artifact.metadata.results ?? [];
  const provider =
    typeof artifact.metadata["provider"] === "string" ? artifact.metadata["provider"] : null;

  return (
    <div className="space-y-3 rounded-2xl border border-border/70 bg-background/60 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-accent text-accent-foreground">
            <Globe className="h-4 w-4" />
          </span>
          <div>
            <p className="font-display text-base font-bold">Course recommendations</p>
            <p className="text-xs text-muted-foreground">
              Only verified web results are listed below.
            </p>
          </div>
        </div>
        {provider ? <StudyBadge tone="info">Source: {provider}</StudyBadge> : null}
      </div>

      {results.length ? (
        <ul className="space-y-2">
          {results.map((result, index) => (
            <li
              key={`${artifact.id}-result-${index}`}
              className="rounded-xl border border-border/70 bg-card p-3"
            >
              <a
                href={result.url}
                target="_blank"
                rel="noreferrer noopener"
                className="group inline-flex items-start gap-2 text-sm font-semibold text-primary hover:underline"
              >
                <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{result.title}</span>
              </a>
              <p className="mt-1 text-xs text-muted-foreground">{hostOf(result.url)}</p>
              {result.snippet ? (
                <p className="mt-1.5 text-sm leading-6 text-foreground/80">{result.snippet}</p>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">No verified course results were returned.</p>
      )}

      <p className="text-[11px] leading-5 text-muted-foreground">
        Details such as price, level, and availability can change - confirm them on the provider's
        page.
      </p>
    </div>
  );
}
