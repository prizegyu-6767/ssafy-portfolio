from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=50)

    def __str__(self):
        return self.name


class Book(models.Model):
    category = models.ForeignKey(
        Category, on_delete=models.CASCADE, related_name='books'
    )
    title = models.CharField(max_length=200)
    # fixture 중 description 이 빈 문자열("")인 도서가 있으므로 blank=True
    description = models.TextField(blank=True)
    isbn = models.CharField(max_length=13)
    cover = models.URLField(max_length=200)
    publisher = models.CharField(max_length=100)
    pub_date = models.DateField()
    author = models.CharField(max_length=100)
    # fixture 의 customer_review_rank 는 모두 정수(int)
    customer_review_rank = models.IntegerField()

    def __str__(self):
        return self.title


class Thread(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='threads')
    title = models.CharField(max_length=100)
    content = models.TextField()
    reading_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class Comment(models.Model):
    thread = models.ForeignKey(
        Thread, on_delete=models.CASCADE, related_name='comments'
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.content
