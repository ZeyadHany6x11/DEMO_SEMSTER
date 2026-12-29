export function BackpropDiagram({ className }: { className?: string }) {
  const inputs = [78, 110, 142];
  const hidden = [72, 98, 124, 150];
  const output = 111;

  return (
    <div
      className={
        className ??
        "rounded-2xl border border-border/70 bg-background/60 p-3 shadow-soft"
      }
    >
      <svg
        viewBox="0 0 280 236"
        role="img"
        aria-label="Diagram of a neural network: the forward pass flows from three input nodes through four hidden nodes to one output prediction, and the backward pass propagates the error back through the network to update the weights."
        className="h-auto w-full"
      >
        <defs>
          <marker
            id="study-arrow-forward"
            viewBox="0 0 10 10"
            refX="8"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 0 L 10 5 L 0 10 z" fill="var(--primary)" />
          </marker>
          <marker
            id="study-arrow-back"
            viewBox="0 0 10 10"
            refX="8"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 0 L 10 5 L 0 10 z" fill="var(--destructive)" />
          </marker>
        </defs>

        <text
          x="140"
          y="17"
          textAnchor="middle"
          fontSize="12.5"
          fontWeight="700"
          fill="var(--primary)"
        >
          Forward Pass
        </text>
        <text x="140" y="31" textAnchor="middle" fontSize="10.5" fill="var(--muted-foreground)">
          (compute prediction)
        </text>
        <line
          x1="56"
          y1="43"
          x2="222"
          y2="43"
          stroke="var(--primary)"
          strokeWidth="1.8"
          markerEnd="url(#study-arrow-forward)"
        />

        {inputs.flatMap((inputY) =>
          hidden.map((hiddenY) => (
            <line
              key={`in-${inputY}-${hiddenY}`}
              x1="52"
              y1={inputY}
              x2="128"
              y2={hiddenY}
              stroke="var(--border)"
              strokeWidth="1"
            />
          )),
        )}
        {hidden.map((hiddenY) => (
          <line
            key={`out-${hiddenY}`}
            x1="152"
            y1={hiddenY}
            x2="228"
            y2={output}
            stroke="var(--border)"
            strokeWidth="1"
          />
        ))}

        {inputs.map((inputY) => (
          <circle
            key={`input-${inputY}`}
            cx="40"
            cy={inputY}
            r="10"
            fill="var(--info-soft)"
            stroke="var(--info)"
            strokeWidth="1.4"
          />
        ))}
        {hidden.map((hiddenY) => (
          <circle
            key={`hidden-${hiddenY}`}
            cx="140"
            cy={hiddenY}
            r="10"
            fill="var(--accent)"
            stroke="var(--primary)"
            strokeWidth="1.4"
          />
        ))}
        <circle cx="240" cy={output} r="10" fill="var(--destructive)" fillOpacity="0.15" stroke="var(--destructive)" strokeWidth="1.4" />

        <line
          x1="224"
          y1="186"
          x2="58"
          y2="186"
          stroke="var(--destructive)"
          strokeWidth="1.8"
          markerEnd="url(#study-arrow-back)"
        />
        <text x="140" y="207" textAnchor="middle" fontSize="12.5" fontWeight="700" fill="var(--destructive)">
          Backward Pass
        </text>
        <text x="140" y="222" textAnchor="middle" fontSize="10.5" fill="var(--muted-foreground)">
          (propagate error &amp; update weights)
        </text>
      </svg>
    </div>
  );
}
