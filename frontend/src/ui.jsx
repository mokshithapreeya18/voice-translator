// Small wrappers around Astryx, so every screen builds its controls the same way.
import { Banner } from "@astryxdesign/core/Banner";
import { BottomSheet } from "@astryxdesign/core/BottomSheet";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Selector } from "@astryxdesign/core/Selector";
import { Switch } from "@astryxdesign/core/Switch";

export { Button, IconButton, Banner };

export const CROSS = (
  <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><path d="M6 6l12 12M18 6L6 18" /></svg>
);

export function CloseButton({ label, onClick, className }) {
  return <IconButton label={label} icon={CROSS} variant="ghost" size="md" className={className} onClick={onClick} />;
}

// A list to choose one from: a popover on a computer, a bottom sheet on a phone.
export function Pick({ label, value, onChange, options, hideLabel = false, search = false, disabled = false, icon, className }) {
  return (
    <Selector
      label={label}
      isLabelHidden={hideLabel}
      value={String(value)}
      options={options}
      onChange={(v) => { if (v != null) onChange(v); }}
      hasSearch={search}
      searchPlaceholder="Search"
      presentation="adaptive"
      size="md"
      isDisabled={disabled}
      startIcon={icon}
      containerClassName={className}
      width="100%"
    />
  );
}

export function Toggle({ label, value, onChange, description, disabled, className }) {
  return (
    <div className={`toggle ${className || ""}`}>
      <Switch label={label} value={!!value} onChange={(v) => onChange(v)} description={description} isDisabled={disabled} labelPosition="start" labelSpacing="spread" width="100%" />
    </div>
  );
}

// A window in the middle of the screen. Escape and a tap outside close it unless `required`.
export function Win({ open = true, onClose, title, subtitle, children, required = false, form = false, className = "", width = 440, label }) {
  return (
    <Dialog isOpen={open} onOpenChange={(v) => { if (!v && onClose) onClose(); }} purpose={required ? "required" : form ? "form" : "info"} width={width} maxHeight="88dvh" aria-label={label || title}>
      <div className={`win ${className}`}>
        {title && <DialogHeader title={title} subtitle={subtitle} onOpenChange={onClose ? () => onClose() : undefined} />}
        {children}
      </div>
    </Dialog>
  );
}

export function Sheet({ open, onClose, label, children, className = "" }) {
  return (
    <BottomSheet isOpen={open} onOpenChange={(v) => { if (!v) onClose(); }} label={label} height="hug">
      <div className={`sheet-body ${className}`}>{children}</div>
    </BottomSheet>
  );
}

export function Note({ status = "info", title, detail, onClose, closeLabel, action, className = "" }) {
  return (
    <div className={`note-wrap ${className}`}>
      <Banner status={status} title={title} description={detail} isDismissable={!!onClose} onDismiss={onClose} dismissLabel={closeLabel} endContent={action} elevation="med" />
    </div>
  );
}
