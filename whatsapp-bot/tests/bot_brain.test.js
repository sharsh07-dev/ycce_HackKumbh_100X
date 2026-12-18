import assert from 'node:assert/strict';
import { buildAndSaveBotModel } from '../src/train.js';
import { AquaSentinelBotBrain } from '../src/bot_brain.js';
import { SubscribersStore } from '../src/subscribers_store.js';

async function runTests() {
  // 1. Training pipeline achieves strong holdout accuracy and indexes verified CGWB policy chunks
  const report = buildAndSaveBotModel();
  assert.ok(report.policy_documents_indexed >= 3, 'Expected policy documents indexed');
  assert.ok(report.policy_chunks_indexed >= 10, 'Expected policy chunks indexed');
  assert.ok(report.validation_accuracy >= 0.85, `Expected validation accuracy >= 0.85, got ${report.validation_accuracy}`);

  const subscribers = new SubscribersStore();
  const brain = new AquaSentinelBotBrain({ subscribers });

  // 2. Trained intent classification across EN / HI / MR
  assert.equal(brain.classifyIntent('status of NGP-HNG-01').intent, 'station_status');
  assert.equal(brain.classifyIntent('forecast NGP-HNG-01').intent, 'forecast_outlook');
  assert.equal(brain.classifyIntent('recharge NGP-HNG-01').intent, 'recharge_extraction');
  assert.equal(brain.classifyIntent('7d and 6m prediction').intent, 'forecast_outlook');
  assert.equal(brain.classifyIntent('why was fake spike filtered vs real spike').intent, 'fault_vs_depletion');
  assert.equal(brain.classifyIntent('cgwb artificial recharge shaft for basalt').intent, 'policy_intervention');
  assert.equal(brain.classifyIntent('मराठी मध्ये बोला').intent, 'set_language');
  assert.equal(brain.classifyIntent('i have an enquiry').intent, 'log_enquiry');

  // 3. Policy RAG fallback returns real document citations (never ungrounded generic text)
  const policyOut = await brain.generateReply({ message: 'what recharge structure for deccan basalt critical block?' });
  assert.equal(policyOut.intent, 'policy_intervention');
  assert.match(policyOut.reply, /Manual on Artificial Recharge|Atal Bhujal|CGWB/i);
  assert.match(policyOut.reply, /Have another enquiry/i);

  // 4. Interactive multi-turn enquiry prompts: pressing "1" asks which station; replying "Hingna" answers status
  const s1 = await brain.generateReply({ message: '1', sessionId: 'test-session-1' });
  assert.equal(s1.awaiting, 'station');
  assert.match(s1.reply, /Which groundwater station/i);

  const s2 = await brain.generateReply({ message: 'Hingna', sessionId: 'test-session-1' });
  assert.equal(s2.intent, 'station_status');
  assert.equal(s2.station_code, 'NGP-HNG-01');

  // 5. Interactive "6" direct field/groundwater enquiry logging flow
  const e1 = await brain.generateReply({ message: '6', sessionId: 'test-session-2' });
  assert.equal(e1.awaiting, 'enquiry_station');
  const e2 = await brain.generateReply({ message: 'NGP-HNG-01', sessionId: 'test-session-2' });
  assert.match(e2.reply, /describe your/i);
  const e3 = await brain.generateReply({ message: 'Water depth dropped sharply near feeder', sessionId: 'test-session-2' });
  assert.equal(e3.intent, 'log_enquiry');
  assert.match(e3.reply, /ENQ-/);

  // 6. Multilingual real_spike / fake_spike broadcast format check includes enquiry prompt
  const fakeMsg = await brain.formatLiveSignalBroadcast(
    { mode: 'fake_spike', station_code: 'NGP-NAG-01', water_level_depth_m: 44.8, discharge_lps: 1.1 },
    'en'
  );
  assert.match(fakeMsg, /FAKE SPIKE/);
  assert.match(fakeMsg, /Have another enquiry/i);

  const realMr = await brain.formatLiveSignalBroadcast(
    { mode: 'real_spike', station_code: 'NGP-HNG-01', water_level_depth_m: 20.85, discharge_lps: 8.6 },
    'mr'
  );
  assert.match(realMr, /REAL SPIKE/);
  assert.match(realMr, /20\.85 m/);

  console.log('ALL WHATSAPP BOT TRAINING & ENQUIRY TESTS PASSED!');
}

runTests().catch((err) => {
  console.error(err);
  process.exit(1);
});
