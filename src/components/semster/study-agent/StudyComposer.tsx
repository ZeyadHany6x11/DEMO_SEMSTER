import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Loader2, Mic, Paperclip, SendHorizontal } from "lucide-react";
import { STUDY_ACCEPT, useStudyUpload } from "./useStudyUpload";

export function StudyComposer({
  onSend,
  sending,
  placeholder,
}: {
  onSend: (message: string) => void;
  sending: boolean;
  placeholder: string;
}) {
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const { inputRef, openPicker, onInputChange, uploading } = useStudyUpload();

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 144)}px`;
  }, [value]);

  const canSend = value.trim().length > 0 && !sending;

  const submit = (event?: FormEvent<HTMLFormElement>) => {
    event?.preventDefault();
    const message = value.trim();
    if (!message || sending) return;
    setValue("");
    onSend(message);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <form
      onSubmit={submit}
      className="rounded-2xl border border-border/80 bg-card p-1.5 shadow-soft transition focus-within:border-primary/45 focus-within:ring-4 focus-within:ring-primary/10"
    >
      <div className="flex items-end gap-1.5">
        <button
          type="button"
          onClick={openPicker}
          disabled={uploading}
          aria-label="Attach study files"
          title={
            uploading ? "Uploading files…" : "Attach PDF, DOCX, PPTX, XLSX, text or image files"
          }
          className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-muted-foreground transition hover:bg-muted hover:text-foreground disabled:opacity-50"
        >
          {uploading ? (
            <Loader2 className="h-[18px] w-[18px] animate-spin" />
          ) : (
            <Paperclip className="h-[18px] w-[18px]" />
          )}
        </button>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={STUDY_ACCEPT}
          className="hidden"
          onChange={(event) => void onInputChange(event)}
        />

        <textarea
          ref={textareaRef}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={onKeyDown}
          rows={1}
          maxLength={4000}
          aria-label="Message the Study Agent"
          placeholder={placeholder}
          className="max-h-36 min-h-10 min-w-0 flex-1 resize-none self-center bg-transparent px-1 py-2 text-[15px] leading-6 text-foreground outline-none placeholder:text-muted-foreground/80"
        />

        <button
          type="button"
          disabled
          aria-label="Voice input is not available"
          title="Voice input is not connected to the Study Agent yet."
          className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-muted-foreground/60"
        >
          <Mic className="h-[18px] w-[18px]" />
        </button>
        <button
          type="submit"
          disabled={!canSend}
          aria-label={sending ? "Sending message" : "Send message"}
          className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-primary to-[#6d4df5] text-white shadow-glow transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-45 disabled:shadow-none"
        >
          {sending ? (
            <Loader2 className="h-[18px] w-[18px] animate-spin" />
          ) : (
            <SendHorizontal className="h-[18px] w-[18px]" />
          )}
        </button>
      </div>
    </form>
  );
}
