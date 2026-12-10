from django.db import models
from django.conf import settings
from django.utils import timezone
from django.utils.text import slugify


class Quizzes(models.Model):

    title = models.CharField(max_length=255)
    # null=True (not just blank=True) for the same reason as QuizAttempt.certificate_id
    # below: a unique field can't have more than one row storing '' -- auto-generated
    # in save() the first time a quiz is saved, so this is only ever null in between
    # migration and the next save.
    slug = models.SlugField(max_length=255, unique=True, null=True, blank=True)
    description = models.TextField(blank=True, null=True)
    certificate_text = models.TextField(blank=True, null=True)
    image = models.ImageField(upload_to="quiz/images", blank=True, null=True)
    logo_1 = models.ImageField(upload_to="quiz/authorities/logos")
    logo_2 = models.ImageField(upload_to="quiz/authorities/logos")
    # Authority 1
    authority1_name = models.CharField(max_length=255)
    authority1_designation = models.CharField(max_length=255)
    authority1_sign_image = models.ImageField(upload_to="quiz/authorities/signatures")
    authority2_name = models.CharField(max_length=255)
    authority2_designation = models.CharField(max_length=255)
    authority2_sign_image = models.ImageField(upload_to="quiz/authorities/signatures")
    quiz_time = models.IntegerField(default=0, blank=False, null=False)  # minutes
    status = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # MyGov-style scheduling & attempt rules
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)
    questions_per_attempt = models.IntegerField(default=10)
    # 2026-11-05: pre-training test. When on, the landing page with ?mode=pre
    # runs the same quiz as a "before training" test: same bank, no reveal
    # of answers, no pass/certificate -- only the score, so the report can
    # compare it with the normal (after-training) attempt.
    pretest_enabled = models.BooleanField(default=False, db_default=False)
    # 2026-12-01 (user): which quizzes can be played as a Group Quiz Show (and show "Play as a group")
    group_enabled = models.BooleanField(default=False, db_default=False)
    # 2026-12-08 (user: every quiz belongs to one of Uplift's 4 programmes / thematic areas; colour per area)
    PROGRAMME_CHOICES = [
        ("social", "Social Protection & Financial Inclusion"),
        ("livelihood", "Livelihood Enhancement & Entrepreneurship Development"),
        ("capacity", "Institutional Strengthening & Community Development"),
        ("digital", "Digital Empowerment & Cyber Awareness"),
    ]
    programme = models.CharField(max_length=20, choices=PROGRAMME_CHOICES, blank=True, default="", db_default="")
    pass_threshold = models.IntegerField(default=60)
    one_attempt_only = models.BooleanField(default=True)
    leaderboard_public = models.BooleanField(default=False)

    # Certificate (Part I)
    certificate_enabled = models.BooleanField(default=True)
    certificate_background = models.ImageField(upload_to="quiz/certificate_bg", blank=True, null=True)

    # Certificate layout nudging (Part J) -- lets an admin reposition the
    # name/score text vertically to fit a specific background image,
    # without needing a code change or template edit.
    name_top_pct = models.FloatField(default=42.0)
    score_top_pct = models.FloatField(default=64.0)

    # Certificate design (Part K) -- color/texture/logo-position controls
    # for the built-in background (ignored when certificate_background is
    # uploaded, same as name_top_pct/score_top_pct above). Defaults match
    # the values that were hardcoded in quizzes/cert_image.py and this
    # page's own SVG before this field existed, so an existing quiz's
    # certificate doesn't change unless an admin actually edits these.
    certificate_accent_color = models.CharField(max_length=7, default="#C8A951")
    certificate_name_color = models.CharField(max_length=7, default="#1B4332")
    certificate_paper_color = models.CharField(max_length=7, default="#FAF8EF")
    CERTIFICATE_PATTERN_CHOICES = [("classic", "Classic (guilloche + medallion)"), ("plain", "Plain (solid color, no pattern)")]
    certificate_pattern = models.CharField(max_length=10, choices=CERTIFICATE_PATTERN_CHOICES, default="classic")
    logo1_x_pct = models.FloatField(default=14.0)
    logo1_y_pct = models.FloatField(default=11.0)
    logo2_x_pct = models.FloatField(default=86.0)
    logo2_y_pct = models.FloatField(default=11.0)

    # Certificate design (Part L) -- border style, title color, corner
    # decoration on/off (previously tied to certificate_pattern, now its
    # own independent toggle), and a name-font choice. certificate_pattern
    # still controls the guilloche texture/medallion wash; corners no
    # longer ride along with it.
    CERTIFICATE_BORDER_CHOICES = [
        ("triple", "Triple line (classic)"),
        ("double", "Double line"),
        ("single", "Single line"),
    ]
    certificate_border_style = models.CharField(max_length=10, choices=CERTIFICATE_BORDER_CHOICES, default="triple")
    certificate_title_color = models.CharField(max_length=7, default="#111111")
    certificate_corners_enabled = models.BooleanField(default=True)
    CERTIFICATE_NAME_FONT_CHOICES = [
        ("script", "Script (cursive)"),
        ("serif", "Elegant serif"),
        ("bold", "Bold serif"),
    ]
    certificate_name_font = models.CharField(max_length=10, choices=CERTIFICATE_NAME_FONT_CHOICES, default="script")

    @property
    def is_live(self):
        if not self.status:
            return False
        now = timezone.now()
        if self.start_date and now < self.start_date:
            return False
        if self.end_date and now > self.end_date:
            return False
        return True

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title) or "quiz"
            candidate = base
            suffix = 1
            while Quizzes.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                suffix += 1
                candidate = f"{base}-{suffix}"
            self.slug = candidate

        # Normalise logos/signatures on upload (Part H, Layer 1) -- only
        # touches a field when a NEW file was just assigned to it
        # (FieldFile._committed is False for an unsaved upload, True once
        # persisted), so re-saving the quiz for unrelated reasons never
        # re-normalises an already-normalised image.
        from .imaging import LOGO_BOX, SIGN_BOX, normalized_file, normalized_certificate_background, normalized_banner

        for field_name, box, strip_white in (
            ("logo_1", LOGO_BOX, False),
            ("logo_2", LOGO_BOX, False),
            ("authority1_sign_image", SIGN_BOX, True),
            ("authority2_sign_image", SIGN_BOX, True),
        ):
            f = getattr(self, field_name)
            if f and not f._committed:
                normalized = normalized_file(f.file, box, strip_white=strip_white, name_hint=field_name)
                f.save(normalized.name, normalized, save=False)

        # certificate_background gets its own normalize path (Part J) --
        # no thumbnailing, just orientation/format cleanup, since it's a
        # full-bleed print backdrop, not a small logo.
        bg = self.certificate_background
        if bg and not bg._committed:
            normalized_bg = normalized_certificate_background(bg.file)
            bg.save(normalized_bg.name, normalized_bg, save=False)

        # Banner (Part K) -- exif_transpose + re-encode as WEBP only, no
        # resize/crop here; the 16:10 ratio is already enforced at upload
        # time in the view, so the file arriving here is already correct.
        img = self.image
        if img and not img._committed:
            normalized_img = normalized_banner(img.file)
            img.save(normalized_img.name, normalized_img, save=False)

        super().save(*args, **kwargs)

    def _translation(self, lang):
        if not lang or lang == "en":
            return None
        # .translations is prefetched with to_attr="_prefetched_translations"
        # in the hot paths (QuizLandingView, QuizTakeView) precisely so this
        # never issues a query per quiz/question in a loop -- falls back to
        # a real query here only for code paths that didn't prefetch (e.g.
        # the admin edit form loading a single quiz).
        cached = getattr(self, "_prefetched_translations", None)
        if cached is not None:
            return next((t for t in cached if t.language_id == lang), None)
        return self.translations.filter(language_id=lang).first()

    # Colours are light tints of the ULF website sector colours, readable on Sahyog's dark-green theme.
    PROGRAMMES = {
        "social": {"short": "SAHYOG", "color": "#3ddc84", "url": "https://www.upliftlivefoundation.org/social-protection/"},
        "livelihood": {"short": "UNNATI", "color": "#f2c94c", "url": "https://www.upliftlivefoundation.org/entrepreneurship-development/"},
        "capacity": {"short": "UTTKARSH", "color": "#4fd1b8", "url": "https://www.upliftlivefoundation.org/community-capacity-building/"},
        "digital": {"short": "SAKSHAM", "color": "#b794f6", "url": "https://www.upliftlivefoundation.org/digital-literacy-cyber-security/"},
    }

    @property
    def programme_info(self):
        p = self.PROGRAMMES.get(self.programme or "")
        if not p:
            return None
        return dict(p, key=self.programme, name=dict(self.PROGRAMME_CHOICES)[self.programme])

    def title_for(self, lang="en"):
        t = self._translation(lang)
        return (t.title if t and t.title else self.title)

    def description_for(self, lang="en"):
        t = self._translation(lang)
        return (t.description if t and t.description else self.description)


class Language(models.Model):
    """One row per supported language. Seeded via the seed_languages
    management command with English + all 22 languages in the Indian
    Constitution's Eighth Schedule -- 'code' is the field Questions/Quizzes
    translations and QuizAttempt.language key off, kept as a plain string
    (not a FK to this table) on those so a Language row can be deactivated
    or even removed later without a cascading delete touching real
    attempt/translation history."""
    code = models.CharField(max_length=10, primary_key=True)  # ISO 639-1 where one exists, e.g. 'hi', 'ta'
    name = models.CharField(max_length=50)          # English name, e.g. "Tamil"
    native_name = models.CharField(max_length=50)   # e.g. "தமிழ்"
    is_active = models.BooleanField(default=True, db_index=True)
    sort_order = models.IntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class MainQuestionManager(models.Manager):
    """2026-12-09: the main quiz, certificates, reports, group shows etc. never see Jaagruk Champion's own
    real-life questions (champ_only); those are reached only through Questions.all_objects."""
    def get_queryset(self):
        return super().get_queryset().filter(champ_only=False)


class Questions(models.Model):
    objects = MainQuestionManager()
    all_objects = models.Manager()
    quiz = models.ForeignKey(Quizzes, on_delete=models.CASCADE, related_name="questions")
    question = models.TextField()
    option_1 = models.CharField(max_length=255)
    option_2 = models.CharField(max_length=255)
    option_3 = models.CharField(max_length=255)
    option_4 = models.CharField(max_length=255)
    OPTION_CHOICES = ((1, "Option 1"),(2, "Option 2"), (3, "Option 3"),(4, "Option 4"))
    correct_option = models.IntegerField(choices=OPTION_CHOICES)
    explanation = models.TextField(blank=True, default="")
    # 2026-12-04 topic-wise analysis (user: "kis topic par knowledge kam hai"). Short label shared by
    # several questions of one quiz, e.g. "Savings and Bank Account". Blank = shown as "Other".
    topic = models.CharField(max_length=80, blank=True, default="", db_default="")
    # 2026-12-09 (user: "practical based question bhi add karo easy, medium, hard tino question mix")
    DIFFICULTY_CHOICES = [("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard")]
    difficulty = models.CharField(max_length=8, choices=DIFFICULTY_CHOICES, default="medium", db_default="medium", db_index=True)
    practical = models.BooleanField(default=False, db_default=False)   # real-life situation question
    # 2026-12-09 (user: Champion questions "real life example se jude ho, sidhe sidhe nahi" -> "Sirf Champion")
    champ_only = models.BooleanField(default=False, db_default=False, db_index=True)
    # 2026-12-09: optional picture shown above the options (e.g. a card, an app screen, a label)
    image = models.ImageField(upload_to="quiz/question_images", blank=True, null=True)

    @property
    def options_list(self):
        return [(1, self.option_1), (2, self.option_2), (3, self.option_3), (4, self.option_4)]

    def _translation(self, lang):
        if not lang or lang == "en":
            return None
        cached = getattr(self, "_prefetched_translations", None)
        if cached is not None:
            return next((t for t in cached if t.language_id == lang), None)
        return self.translations.filter(language_id=lang).first()

    def text_for(self, lang="en"):
        t = self._translation(lang)
        return (t.question_text if t and t.question_text else self.question)

    def explanation_for(self, lang="en"):
        t = self._translation(lang)
        return (t.explanation if t and t.explanation else self.explanation)

    def options_for(self, lang="en"):
        """Same shape as options_list (kept as the untouched, pre-existing
        no-arg property above -- two live call sites already use it as a
        property, not a method) but language-aware, falling back to English
        per-option whenever that specific option's translation is blank."""
        t = self._translation(lang)
        if t:
            return [
                (1, t.option_1 or self.option_1),
                (2, t.option_2 or self.option_2),
                (3, t.option_3 or self.option_3),
                (4, t.option_4 or self.option_4),
            ]
        return self.options_list


class QuizTranslation(models.Model):
    quiz = models.ForeignKey(Quizzes, on_delete=models.CASCADE, related_name="translations")
    language = models.ForeignKey(Language, on_delete=models.CASCADE, related_name="quiz_translations")
    title = models.CharField(max_length=255, blank=True, default="")
    description = models.TextField(blank=True, default="")

    class Meta:
        unique_together = [("quiz", "language")]


class QuestionTranslation(models.Model):
    question = models.ForeignKey(Questions, on_delete=models.CASCADE, related_name="translations")
    language = models.ForeignKey(Language, on_delete=models.CASCADE, related_name="question_translations")
    question_text = models.TextField(blank=True, default="")
    option_1 = models.CharField(max_length=255, blank=True, default="")
    option_2 = models.CharField(max_length=255, blank=True, default="")
    option_3 = models.CharField(max_length=255, blank=True, default="")
    option_4 = models.CharField(max_length=255, blank=True, default="")
    explanation = models.TextField(blank=True, default="")

    class Meta:
        unique_together = [("question", "language")]


class Training(models.Model):
    """A specific, named training/workshop session tied to one quiz and
    one trainer -- e.g. two different batches of the same Bio-Enzyme quiz
    can each have their own Training row with a different trainer, so the
    same quiz content serves multiple real-world sessions without forcing
    one trainer identity onto all of them (user-reported: "har bio enzyme
    ki trainer Rinku Thakur nhi hogi" -- confirmed not everyone running
    this quiz's training is the same person).

    A participant picks one of a quiz's Training rows (or types a free-
    text name if theirs isn't listed yet -- see QuizAttempt.
    training_other_text) right before starting; see
    QuizLandingView/QuizTakeView._get_or_create_attempt. trainer is a User
    row with user_type=3 ("Trainer" -- see accounts.models.User), who logs
    in separately (TrainerLoginView) to see only attempts tied to their
    OWN Training rows (TrainerDashboardView), never the full admin
    analytics panel."""
    quiz = models.ForeignKey(Quizzes, on_delete=models.CASCADE, related_name="trainings")
    trainer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trainings_conducted",
        limit_choices_to={"user_type": 3},
    )
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.quiz.title} \u2014 {self.trainer})"


def place_of(user):
    """'District, State' from a user's profile ('' when unknown). 'Lakshadweep, Lakshadweep' -> once."""
    parts = []
    try:
        for x in ((user.district.name if user.district_id else ""), (user.state.state if user.state_id else "")):
            x = (x or "").strip()
            x = {"national capital territory of delhi": "Delhi"}.get(x.lower(), x)
            if x and x.lower() not in [y.lower() for y in parts]:
                parts.append(x)
    except Exception:
        return ""
    return ", ".join(parts)[:160]


class RealAttemptManager(models.Manager):
    """Default manager: real (after-training) attempts only. Pre-training
    test attempts (kind="pre") are hidden from every existing query --
    certificates, one-attempt lock, leaderboards, analytics, partner exports
    -- so they can never be counted as a real attempt by accident. Code that
    needs them uses QuizAttempt.all_objects explicitly."""
    def get_queryset(self):
        return super().get_queryset().filter(kind=QuizAttempt.KIND_MAIN)


class QuizAttempt(models.Model):
    KIND_MAIN = "main"
    KIND_PRE = "pre"
    # 2026-12-08 (user "sab karo"): short practice round (10 questions). Hidden from the default manager like
    # pre-tests: never a certificate, never a one-attempt lock, never in analytics/leaderboards.
    KIND_SHORT = "short"
    # 2026-12-09: "Jaagruk Champion" ladder game (quizzes/champion.py). Hidden from the default manager like short
    # rounds: no quiz certificate, no one-attempt lock, not in the main analytics.
    KIND_CHAMP = "champ"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quiz_attempts")
    quiz = models.ForeignKey(Quizzes, on_delete=models.CASCADE, related_name="attempts")
    # Populated at submit time; default 0 because the attempt row is now created
    # when the participant starts the quiz (see QuizTakeView), before a score exists.
    score = models.IntegerField(default=0)
    total_questions = models.IntegerField(default=0)
    percentage = models.FloatField(default=0)
    passed = models.BooleanField(default=False)
    time_taken_seconds = models.IntegerField(null=True, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    # The randomly-sampled question set for THIS attempt, fixed at creation.
    # Never read the question set from request.session -- gunicorn restarts,
    # session expiry, and a second browser tab all destroy session state
    # mid-quiz, but this row survives all three.
    question_ids = models.JSONField(default=list)

    # Certificate (Part I). null=True (not just blank=True) is required here:
    # a CharField that's `unique=True` can't have more than one row storing
    # '' -- most attempts never get a certificate, so unset must be NULL,
    # since MySQL allows many NULLs but not many empty-string duplicates
    # under a unique constraint.
    certificate_id = models.CharField(max_length=32, unique=True, null=True, blank=True)
    certificate_issued_at = models.DateTimeField(null=True, blank=True)

    # Demo/seed data marker -- lets the analytics dashboard demo without
    # polluting real numbers. Every analytics query excludes these by
    # default; a demo row can never issue a certificate or count against
    # one_attempt_only (see CertificateView, QuizTakeView).
    is_demo = models.BooleanField(default=False, db_index=True)

    # Where the participant came from (whatsapp/sms/facebook/email/qr/direct).
    # Always whitelist-validated before it ever reaches this field (see
    # quizzes.views.clean_source) -- it gets rendered back in the admin
    # analytics dashboard, so an unvalidated value would be an XSS vector.
    source = models.CharField(max_length=20, default="direct", db_index=True)

    # Language the participant chose at Start Quiz -- 'en' or a Language.code
    # (see clean_language() in views.py, which validates against active
    # Language rows before this is ever set, same pattern as source/
    # clean_source above). Not a FK to Language: fixed for the life of the
    # attempt so the review/certificate screens stay consistent with what
    # was actually shown during the attempt even if a Language row is later
    # deactivated or a translation edited, and a plain string means neither
    # of those admin actions ever has to worry about attempt history.
    language = models.CharField(max_length=10, default="en")

    # Enforces "only one LIVE attempt per (user, quiz)" -- what actually
    # stops two simultaneous taps on "Start Quiz" (or two open tabs)
    # from racing into two in-progress attempts. This is deliberately NOT a
    # Meta.UniqueConstraint(condition=Q(completed_at__isnull=True)): Django
    # accepts that declaration, but MySQL does not support unique
    # constraints with a condition (models.W036) -- the migration applies
    # "successfully" while silently creating no constraint at all, which is
    # worse than an obvious failure. This column is the portable
    # workaround: set to "<user_id>_<quiz_id>" while the attempt is live,
    # set back to NULL the moment it completes (see quiz_submit). A plain
    # UniqueConstraint on this column is fully supported by MySQL, and
    # MySQL (like every mainstream RDBMS) allows unlimited rows with NULL
    # in a unique-constrained column, so completed attempts simply drop out
    # of the uniqueness check instead of needing a real partial index.
    live_lock = models.CharField(max_length=64, unique=True, null=True, blank=True)

    # Which training (if any) this participant attended before taking the
    # quiz -- asked once, right before Start Quiz, same point language is
    # picked (see QuizLandingView/QuizTakeView._get_or_create_attempt).
    # training is set when they picked one of the quiz's own named Training
    # rows from the dropdown (a real FK, so a trainer's dashboard can group
    # on it exactly, no typos possible). training_other_text is the
    # free-text fallback when they typed their own instead (their training
    # isn't listed yet, or they picked "Other") -- user-reported: many
    # people will misspell/mistype this, so TrainerDashboardView fuzzy-
    # matches these against each trainer's OWN known Training names
    # (difflib, stdlib, no new dependency) to show "same training, just
    # spelled differently" grouped together rather than fragmented rows.
    # SET_NULL (not CASCADE): deleting a Training definition later must
    # never delete the real attempt history recorded against it.
    training = models.ForeignKey(Training, on_delete=models.SET_NULL, null=True, blank=True, related_name="attempts")
    training_other_text = models.CharField(max_length=255, blank=True, default="", db_default="")

    kind = models.CharField(max_length=8, default="main", db_default="main", db_index=True)
    # 2026-12-08: "relaxed" play -- no per-question timer (same questions, same marks, same certificate)
    untimed = models.BooleanField(default=False, db_default=False)
    # 2026-12-09 (user "7 karo"): one 50-50 help per attempt -- the question it was used on (half marks if right)
    fifty_qid = models.IntegerField(null=True, blank=True)
    # 2026-12-09 (user: KBC-style game, name "Jaagruk Champion"): ladder state for kind="champ" attempts --
    # step, banked points, lifelines used, swap reserve, how it ended. Empty for every other kind.
    extra = models.JSONField(default=dict, blank=True)
    # 2026-12-10 (user: "kisne kahan se quiz participate kiya" + "certificate mein bhi dikhe test kahan diya"):
    # "District, State" of the participant, copied from the profile when the attempt is created and then kept
    # fixed, so a later profile change never rewrites where an old test was taken. Shown on the certificate.
    place = models.CharField(max_length=160, blank=True, default="", db_default="")

    def save(self, *args, **kwargs):
        if not self.place and self.user_id:
            self.place = place_of(self.user)
        super().save(*args, **kwargs)

    # First manager = default manager (also used by quiz.attempts,
    # user.quiz_attempts, training.attempts). Keep this order.
    objects = RealAttemptManager()
    all_objects = models.Manager()

    def __str__(self):
        return f"{self.user} - {self.quiz} ({self.score}/{self.total_questions})"


class QuestionResponse(models.Model):
    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name="responses")
    question = models.ForeignKey(Questions, on_delete=models.SET_NULL, null=True)
    question_text_snapshot = models.TextField()
    selected_option = models.CharField(max_length=10)
    correct_option = models.CharField(max_length=10)
    is_correct = models.BooleanField(default=False)
    # null=True, not auto_now_add: added after this table already had real
    # rows, and auto_now_add would have needed a backfill default for all of
    # them anyway. Set explicitly in quiz_answer() at answer time instead --
    # per-question time-taken (Partner Portal's question-wise view) is then
    # this minus the PREVIOUS response's answered_at (or attempt.started_at
    # for the first question), so it's only ever available for attempts
    # answered after this field existed; older ones show "N/A" rather than
    # a fabricated number.
    answered_at = models.DateTimeField(null=True, blank=True)
    # Snapshotted for the same reason as question_text_snapshot: EditQuizView
    # deletes and recreates all Questions rows, which would otherwise orphan
    # this FK (on_delete=SET_NULL) and silently blank the explanation shown
    # in a past attempt's review.
    explanation_snapshot = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            # Users change their answer -- autosave must update_or_create,
            # never create, or a changed answer leaves a duplicate row
            # behind and the "most-failed questions" analytics goes garbage.
            # question=NULL rows (after an admin deletes the question later)
            # are exempt from this -- MySQL treats each NULL as distinct.
            models.UniqueConstraint(
                fields=["attempt", "question"],
                name="one_response_per_question",
            ),
        ]

    def __str__(self):
        return f"attempt {self.attempt_id} - {self.question_text_snapshot[:40]}"



class GroupQuizShow(models.Model):
    """Group quiz show (user 2026-12-01: groups answer together, not individuals).

    A trainer or admin runs it from ONE screen (laptop / projector); groups say their answer aloud and the host
    clicks it. Questions come from an existing quiz. The server checks every answer (the host screen never receives
    the correct option before the answer is given), and keeps the full turn log so the result can be reported.

    groups:   [{"name": "Group A", "members": 6}, ...]
    config:   {"per_group": 5, "seconds": 30, "lang": "en"}
    state:    {"order": [question ids], "turn": int, "used": {group index: ["5050", "pass"]}, "asked": [qid, ...]}
    log:      [{"g": group index, "q": qid, "round": n, "choice": 1-4 | null, "ok": bool, "points": n, "kind": "main"|"bonus",
                "life": "5050"|null, "at": iso time}, ...]
    """
    quiz = models.ForeignKey(Quizzes, on_delete=models.PROTECT, related_name="group_shows")
    # 2026-12-01 (user: "group ka login na bane"): a show can be run without any login -> host is empty and the
    # browser session that created it owns it (owner_key); ip_hash only enforces the daily limit (no raw IP kept).
    host = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="group_shows", null=True, blank=True)
    owner_key = models.CharField(max_length=40, blank=True, default="", db_index=True)
    ip_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    training = models.ForeignKey("Training", on_delete=models.SET_NULL, null=True, blank=True, related_name="group_shows")
    title = models.CharField(max_length=200, blank=True, default="")
    place = models.CharField(max_length=200, blank=True, default="")
    groups = models.JSONField(default=list)
    config = models.JSONField(default=dict)
    state = models.JSONField(default=dict)
    log = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.quiz} – {self.title or self.place or self.created_at:%d %b %Y}"

    def scores(self):
        s = [0] * len(self.groups or [])
        for e in self.log or []:
            if 0 <= int(e.get("g", -1)) < len(s):
                s[int(e["g"])] += int(e.get("points") or 0)
        return s


class TrainerApplication(models.Model):
    """2026-12-01 (user): a trainer can ask for a trainer account themselves. Nothing is created until the CEO
    approves by email (Approve / Reject buttons, signed links). On approval a User (user_type=3) is made with the
    password the applicant chose (only its hash is kept here)."""
    STATUS = (("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected"))
    name = models.CharField(max_length=120)
    mobile = models.CharField(max_length=15, db_index=True)
    email = models.CharField(max_length=255)
    organisation = models.CharField(max_length=200, blank=True, default="")
    place = models.CharField(max_length=200, blank=True, default="")
    topics = models.CharField(max_length=500, blank=True, default="")   # quiz titles the trainer teaches
    experience = models.TextField(blank=True, default="")
    password_hash = models.CharField(max_length=255)
    status = models.CharField(max_length=10, choices=STATUS, default="pending", db_index=True)
    ip_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_note = models.CharField(max_length=255, blank=True, default="")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="trainer_applications")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.mobile}) - {self.status}"


class TrainerReportMail(models.Model):
    """Last time the weak-topic report was emailed for a training, and how many answers it covered then, so a
    report goes out only when new answers have come in."""
    training = models.OneToOneField(Training, on_delete=models.CASCADE, related_name="report_mail")
    sent_at = models.DateTimeField()
    answers_covered = models.PositiveIntegerField(default=0)


class QuizSession(models.Model):
    """2026-12-04 (user: "quiz session har trainer use kar sake"): a trainer starts a session for one training,
    shows a QR code / short code, participants join from their phone WITHOUT login (name + mobile), and the
    trainer sees live progress and the topic-wise result on one screen. Every attempt is tied to the training,
    so the trainer report and Insights 360 count it."""
    quiz = models.ForeignKey(Quizzes, on_delete=models.PROTECT, related_name="sessions")
    training = models.ForeignKey(Training, on_delete=models.PROTECT, related_name="sessions")
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="quiz_sessions")
    code = models.CharField(max_length=12, unique=True)
    lang = models.CharField(max_length=10, default="en")
    state = models.ForeignKey("states.States", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    district = models.ForeignKey("states.District", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    village = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    closes_at = models.DateTimeField()
    closed = models.BooleanField(default=False)

    @property
    def is_open(self):
        from django.utils import timezone
        return not self.closed and timezone.now() < self.closes_at

    def __str__(self):
        return f"{self.code} ({self.quiz.title})"


class SessionParticipant(models.Model):
    """One person who joined a QuizSession. Only a salted hash and the last 4 digits of the mobile are kept
    (to let the same person rejoin), never the full number. user = a separate light participant account
    made for this session (no password, no mobile on the account), so it can never clash with or open a
    real Sahyog Setu login."""
    session = models.ForeignKey(QuizSession, on_delete=models.CASCADE, related_name="participants")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    name = models.CharField(max_length=120)
    mobile_hash = models.CharField(max_length=64)
    mobile_last4 = models.CharField(max_length=4, blank=True, default="")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("session", "mobile_hash")]


class QuizGuest(models.Model):
    """2026-12-04 (user: "har quiz ka QR ho, scan karo quiz do"): a person who scanned a quiz's own QR code and
    took it without login. Same privacy rule as SessionParticipant: only a salted mobile hash + last 4 digits;
    the light account has no password and no mobile."""
    quiz = models.ForeignKey(Quizzes, on_delete=models.CASCADE, related_name="guests")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    name = models.CharField(max_length=120)
    mobile_hash = models.CharField(max_length=64)
    mobile_last4 = models.CharField(max_length=4, blank=True, default="")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("quiz", "mobile_hash")]


class QuizSubmission(models.Model):
    """2026-12-04 (user: "trainer ko quiz upload ka link do, bina approval ke live nahi"): a quiz made by a
    trainer. The quiz stays switched off (status=False) until the CEO approves it from the email buttons."""
    STATUS = (("draft", "Draft"), ("pending", "Waiting for approval"), ("approved", "Approved"), ("rejected", "Rejected"))
    quiz = models.OneToOneField(Quizzes, on_delete=models.CASCADE, related_name="submission")
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="quiz_submissions")
    status = models.CharField(max_length=10, choices=STATUS, default="draft", db_index=True)
    note = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)


class GuestIdentity(models.Model):
    """2026-12-04 (user: "ek baar profile create ki to baar baar nahi puchna, ek hi account se sabhi quiz"):
    one light account per mobile number for everybody who joins without login (QR or session code).
    Only a salted hash of the mobile is kept, plus the last 4 digits."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="guest_identity")
    mobile_hash = models.CharField(max_length=64, unique=True)
    mobile_last4 = models.CharField(max_length=4, blank=True, default="")
    # 2026-12-04: full mobile kept ONLY for the beneficiary sync to FieldOps/MIS (export_quiz_participants).
    # Never on User.mobile (that is a login key) and never shown on any page.
    mobile = models.CharField(max_length=10, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)


class TrainerSignature(models.Model):
    """2026-12-04 (user: "trainer apna signature bhi upload kar sakta hai"; chose: second signature on the
    certificates of that trainer's own training/session). Printed only after the CEO approves it by email."""
    STATUS = (("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected"))
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trainer_signature")
    image = models.ImageField(upload_to="trainer_signatures/")
    status = models.CharField(max_length=10, choices=STATUS, default="pending")
    uploaded_at = models.DateTimeField(auto_now=True)
    decided_at = models.DateTimeField(null=True, blank=True)


class DailyQuestion(models.Model):
    """2026-12-09 Jaagruk Champion -- 'Today's question': one question a day for everyone (quizzes/daily.py)."""
    day = models.DateField(unique=True)
    question = models.ForeignKey(Questions, on_delete=models.CASCADE, related_name="daily_days")

    def __str__(self):
        return f"{self.day} · {self.question_id}"


class DailyAnswer(models.Model):
    """One answer per player per day. player = 'u<user id>' when logged in, else a random browser key (cookie
    sq_pk) -- no name, mobile or IP is kept."""
    day = models.DateField(db_index=True)
    question = models.ForeignKey(Questions, on_delete=models.CASCADE, related_name="daily_answers")
    player = models.CharField(max_length=40)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    choice = models.PositiveSmallIntegerField()
    is_correct = models.BooleanField(default=False)
    language = models.CharField(max_length=8, default="en")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["day", "player"], name="daily_one_answer_per_day")]


class VoiceClip(models.Model):
    """2026-12-09 (user: "AI awaaz nahi, real voice chahiye"): a real person's recording, used by Jaagruk Champion
    instead of any computer voice. kind q = question text, o = one option (option 1-4 as authored), line = a fixed
    host line (quizzes/voice.py LINES). Recorded by staff on /quiz-analytics/voice/."""
    KINDS = (("q", "Question"), ("o", "Option"), ("line", "Host line"))
    language = models.CharField(max_length=8, db_index=True)
    kind = models.CharField(max_length=4, choices=KINDS)
    question = models.ForeignKey(Questions, on_delete=models.CASCADE, null=True, blank=True, related_name="voice_clips")
    option = models.PositiveSmallIntegerField(default=0)
    line_key = models.CharField(max_length=20, blank=True, default="")
    file = models.FileField(upload_to="voice/%Y/%m")
    text_snapshot = models.TextField(blank=True, default="")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["language", "kind", "question"])]
