import { PanelSection, PanelSectionRow, ToggleField, SliderField, Field, DropdownItem, TextField, ButtonItem, staticClasses } from "@decky/ui";
import { callable, definePlugin } from "@decky/api";
import { useEffect, useState } from "react";
import { FaSdCard } from "react-icons/fa";

type Status = { enabled: boolean; interval: number; background: boolean; error: string;
  device: string; filename: string; devices: { id: string; name: string }[] };

const getStatus = callable<[], Status>("get_status");
const setSettings = callable<[enabled: boolean, interval: number, background: boolean, device: string, filename: string], void>("set_settings");

function Content() {
  const [status, setStatus] = useState<Status>();
  const [draft, setDraft] = useState<string>();

  useEffect(() => {
    const refresh = () => getStatus().then(setStatus).catch(console.error);
    refresh();
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, []);

  if (!status) return null;

  const save = (change: Partial<Status>) => {
    const next = { ...status, error: "", ...change };
    setStatus(next);
    setSettings(next.enabled, next.interval, next.background, next.device, next.filename).catch(console.error);
  };

  const state = !status.enabled ? "Stopped" : status.error ? "Not working" : "Running";

  return (
    <>
      <PanelSection>
        <PanelSectionRow>
          <Field label="Status" description={status.error || undefined}>{state}</Field>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label="AntiLag" checked={status.enabled}
            onChange={(enabled) => save({ enabled })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem label="Device" description="The file goes in the root folder of this device."
            strDefaultLabel={status.devices.length ? "Choose a device" : "None connected"}
            rgOptions={status.devices.map((d) => ({ data: d.id, label: d.name }))}
            selectedOption={status.device}
            onChange={(option) => save({ device: option.data })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <TextField label="File name" value={draft ?? status.filename}
            onChange={(e) => setDraft(e.target.value)} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={draft === undefined}
            onClick={() => { save({ filename: draft }); setDraft(undefined); }}>
            Save file name
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <SliderField
            label={`Write interval: ${status.interval}s${status.interval === 3 ? " (default)" : ""}`}
            value={status.interval} min={1} max={10} step={1}
            onChange={(interval) => save({ interval })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label="Run in background" description="Stay on after a reboot"
            checked={status.background} onChange={(background) => save({ background })} />
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title="About">
        <PanelSectionRow>
          <Field focusable={true} label="Why this exists" description="Some devices, such as the ROG Ally X, can stutter when running games from an SD card. The card reader (Realtek RTS525A) can have trouble waking from deep idle, stalling the card for 1–2 seconds." />
        </PanelSectionRow>
        <PanelSectionRow>
          <Field focusable={true} label="What it does" description="AntiLag makes a tiny write to the card every few seconds, so the reader doesn’t drop into that idle state." />
        </PanelSectionRow>
        <PanelSectionRow>
          <Field focusable={true} label="Card wear" description="At the default 3 seconds, running non-stop for a year is about 10.5 million writes. We estimate this uses well under 1% of the life of a typical card of 128 GB or larger. Shorter intervals add more wear." />
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}

export default definePlugin(() => ({
  name: "SD-AntiLag",
  titleView: <div className={staticClasses.Title}>SD-AntiLag</div>,
  content: <Content />,
  icon: <FaSdCard />,
}));
