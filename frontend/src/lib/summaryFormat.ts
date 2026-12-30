import type { SkinTriageResult, UserContext } from '../types';

const URGENCY_LABELS: Record<SkinTriageResult['urgency_level'], string> = {
  self_care_observation: 'Self-care observation (routine monitoring)',
  routine_dermatologist: 'Routine dermatologist visit',
  prompt_dermatologist: 'Prompt dermatologist review',
  urgent_medical_care: 'Urgent in-person medical care',
};

export function formatDoctorSummary(result: SkinTriageResult, context: UserContext): string {
  const lines: string[] = [
    'DermaCortex — POC Skin Observation Summary (Not a Diagnosis)',
    '------------------------------------------------------------',
    `Suggested follow-up pace: ${URGENCY_LABELS[result.urgency_level]}`,
    `Age band: ${context.age_band.replace(/_/g, ' ')}`,
    `Location: ${context.body_location.replace(/_/g, ' ')}`,
    `Duration: ${context.duration.replace(/_/g, ' ')}`,
    `Reported symptoms: ${
      context.symptoms.length > 0
        ? context.symptoms.map((s) => s.replace(/_/g, ' ')).join(', ')
        : 'none selected'
    }`,
    `Prior treatments: ${
      context.prior_treatments.length > 0
        ? context.prior_treatments.map((t) => t.replace(/_/g, ' ')).join(', ')
        : 'none reported'
    }`,
    `Recent exposures: ${
      context.exposures.length > 0
        ? context.exposures.map((e) => e.replace(/_/g, ' ')).join(', ')
        : 'none reported'
    }`,
    `Spreading: ${context.spreading ? 'Yes' : 'No'} | New/changing spot: ${
      context.is_new_or_changing_spot ? 'Yes' : 'No'
    }`,
  ];

  if (context.other_affected_sites.length > 0) {
    lines.push(
      `Other affected sites: ${context.other_affected_sites
        .map((s) => s.replace(/_/g, ' '))
        .join(', ')}`,
    );
  }
  if (context.personal_or_family_history.length > 0) {
    lines.push(
      `Personal/family history: ${context.personal_or_family_history
        .map((h) => h.replace(/_/g, ' '))
        .join(', ')}`,
    );
  }
  if (context.laterality !== 'unsure') {
    lines.push(`Side symmetry: ${context.laterality}`);
  }
  if (context.bumps_fade_within_24h) {
    lines.push('Transient bumps (<24 h): Yes');
  }
  if (context.itch_worse_at_night) {
    lines.push('Itching worse at night: Yes');
  }
  if (context.abcde_flags.length > 0) {
    lines.push(
      `ABCDE notes: ${context.abcde_flags.map((f) => f.replace(/_/g, ' ')).join(', ')}`,
    );
  }
  if (context.free_text_note.trim()) {
    lines.push(`User note: ${context.free_text_note.trim()}`);
  }
  lines.push('');

  if (result.urgency_level === 'urgent_medical_care') {
    lines.push(
      'EMERGENCY: In India call 112 / 108 (or your local emergency number) right away for severe swelling, breathing trouble, high fever, or rapidly worsening pain.',
    );
    lines.push('');
  }

  if (result.red_flags_detected.length > 0) {
    lines.push('Red flags flagged:');
    for (const flag of result.red_flags_detected) {
      lines.push(`- ${flag.label}: ${flag.action_note}`);
    }
    lines.push('');
  }

  lines.push('Objective visual notes:');
  lines.push(`- Photo quality: ${result.image_quality.status.replace(/_/g, ' ')}`);
  if (
    result.visual_features.visible_body_region &&
    result.visual_features.visible_body_region !== 'unclear'
  ) {
    lines.push(
      `- Visible body region: ${result.visual_features.visible_body_region.replace(/_/g, ' ')}`,
    );
  }
  lines.push(`- Morphology: ${result.visual_features.morphology}`);
  lines.push(`- Border: ${result.visual_features.border}`);
  lines.push(`- Color vs. surrounding skin: ${result.visual_features.color_relative_to_skin}`);
  lines.push(`- Scaling / crust: ${result.visual_features.scaling_or_crust}`);
  lines.push(`- Distribution: ${result.visual_features.distribution}`);
  lines.push('');

  if (result.possible_conditions.length > 0) {
    lines.push('Visual pattern matches to discuss with a doctor (not a diagnosis):');
    for (const cond of result.possible_conditions) {
      const pct =
        typeof cond.confidence_score === 'number' && cond.confidence_score > 0
          ? `${Math.round(cond.confidence_score * 100)}% match`
          : `${cond.confidence_tier} match`;
      lines.push(`- ${cond.display_label} (${pct})`);
    }
    lines.push('');
  }

  lines.push('Questions for the doctor:');
  for (const q of result.questions_for_doctor) {
    lines.push(`- ${q}`);
  }
  lines.push('');
  lines.push(`Consent version: ${context.consent_version}`);
  lines.push(result.positioning_notice);

  return lines.join('\n');
}
