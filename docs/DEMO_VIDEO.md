# 1-minute introduction video — storyline

**Title**: 다시 켜진 눈 ("The eye that came back on")

**Concept**: The webcam that kept you company on lonely nights stops working, then wakes up again on a gimbal — this time it *watches over* you. This really happened: the old webcam died when its data cable broke. Use that broken white wire as a prop.

| Time | Scene | On screen / caption | Sound |
|---|---|---|---|
| 0–6 s | Night, one desk lamp. Someone working alone, seen from behind. Grainy webcam POV overlaid in a corner | 「매일 밤, 당신을 보던 눈이 있었어요.」 | Keyboard, soft piano |
| 6–12 s | The POV stutters and freezes. Macro of the frayed white data wire. Screen goes black | 「그런데 어느 날,」 → black | Static, then silence |
| 12–17 s | A hand holding the dead webcam. The empty desk, a sigh | 「그 눈이 꺼졌어요.」 | Silence, clock ticking |
| 17–27 s | Fast montage of rebuilding: soldering, servos, Pico, mounting the camera on the gimbal. Green LED turns on | — | Soldering, rhythm returns |
| 27–32 s | The gimbal wakes: looks around, finds the face, stops. Front shot, "eye contact" | 「다시, 눈을 떴어요.」 | Servo whir, music starts |
| 32–44 s | A day together, ~2 s per cut: follows when you lean · comes looking when you leave the frame · nods at a V sign · circles at a wave · phone buzzes on a smile 「😊 웃는 얼굴, 기록해 뒀어요.」 · dozing → 「😴 잠깐 쉬었다 할까요?」 | Close-ups of the Telegram messages | Light rhythm, notification sounds |
| 44–52 s | Evening, the ivory dashboard on a laptop. Condition card 「바빴지만 웃었던 날」, slow scroll through the smile photos | 「오늘은 12번 웃었고, 5시간 일했어요.」 | Music fades |
| 52–57 s | The person turns off the lamp and leaves. The gimbal turns to watch them go (edge-exit follow), then slowly returns | — | A single piano note |
| 57–60 s | Ivory text on black | **Desk Companion**<br>「혼자가 아니었어요. 당신의 하루를 기록해요.」 | End |

## Shooting notes

- Film the real thing. The 32–44 s montage shows real features, one after another — short cuts give the rhythm
- Webcam POV: screen-record the live view at http://localhost:5001 (the green face box and `Mode: TRACK` read as "the robot's eye")
- 6–12 s: macro of the real broken wire; add the freeze effect in editing. An AI-generated mood shot is acceptable here only
- 52–57 s: the edge-exit follow already looks like seeing someone off — no staging needed
- The final message 「🚶 오늘도 수고했어요」 is not what the bot sends today (it sends 「잠깐 자리를 비웠네요…」); change the LEAVE text in `pc/situation.py` if it should match
- Editing: CapCut for captions and music; warm grade (ivory / orange) to match the dashboard
