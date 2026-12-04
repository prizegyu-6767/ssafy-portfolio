from django.db import models


class ImageAnalysis(models.Model):
    image = models.ImageField(upload_to='uploads/')
    question = models.CharField(max_length=300, default='이 책은 어떤 책이고, 비슷한 책을 추천해줘')
    content = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Speech(models.Model):
    text = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)


class Recommendation(models.Model):
    # TODO [F701] 도서 취향을 입력받는 request_text 필드를 TextField(max_length=300) 로 정의한다.
    request_text = models.TextField(max_length=300)

    use_tier_routing = models.BooleanField(default=False)
    route = models.CharField(max_length=50, blank=True)
    content = models.TextField(blank=True)
    model_used = models.CharField(max_length=50, blank=True)
    image = models.ImageField(upload_to='images/', blank=True)
    score = models.IntegerField(null=True, blank=True)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


# ---------------------------------------------------------------- 추가 기능: 대화형 도서 추천 채팅 (CLAUDE.md §16)
class Conversation(models.Model):
    title = models.CharField(max_length=100, blank=True)          # 첫 사용자 메시지 앞 30자
    tts_enabled = models.BooleanField(default=False)               # 🔊 음성 읽기 ON/OFF
    use_tier_routing = models.BooleanField(default=False)          # F710 재사용
    summary = models.TextField(blank=True)                         # 압축된 이전 대화 요약 (롤링)
    created_at = models.DateTimeField(auto_now_add=True)


class ChatMessage(models.Model):
    ROLE_CHOICES = [
        ('user', 'user'),
        ('assistant', 'assistant'),
    ]
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    image = models.ImageField(upload_to='chat/images/', blank=True)
    audio = models.FileField(upload_to='chat/audio/', blank=True)
    model_used = models.CharField(max_length=50, blank=True)
    is_summarized = models.BooleanField(default=False)             # 요약에 흡수되어 모델에 원문으로 보내지 않음
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # 사용자·AI 메시지를 연달아 저장하면 Windows 에서 created_at 이 같을 수 있어 id 로 순서를 보조한다
        ordering = ['created_at', 'id']
