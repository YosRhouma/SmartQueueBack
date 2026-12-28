from django.db import models
from django.db.models import Case, Count, IntegerField, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone
from apps.users.models import User
from apps.institutions.models import Institution

class TicketQuerySet(models.QuerySet):
    def with_people_ahead(self):
        """Calculate queue positions in SQL, rather than once per ticket."""
        ahead = (
            self.model.objects.filter(
                institution_id=OuterRef('institution_id'),
                queue_date=OuterRef('queue_date'),
                status='waiting',
                number__lt=OuterRef('number'),
            )
            .order_by()
            .values('institution_id', 'queue_date')
            .annotate(total=Count('pk'))
            .values('total')[:1]
        )
        return self.annotate(
            people_ahead_count=Case(
                When(
                    status='waiting',
                    then=Coalesce(Subquery(ahead, output_field=IntegerField()), Value(0)),
                ),
                default=Value(0),
                output_field=IntegerField(),
            ),
        )


class Ticket(models.Model):
    class Status(models.TextChoices):
        WAITING = 'waiting', 'En attente'
        CALLED = 'called', 'Appelé'
        SERVED = 'served', 'Servi'
        CANCELLED = 'cancelled', 'Annulé'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tickets')
    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name='tickets')
    number = models.PositiveIntegerField()  # ex: 42 (le "A042" affiché à l'utilisateur)
    # Each institution has one queue that restarts every day.
    queue_date = models.DateField(default=timezone.localdate, editable=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.WAITING)
    created_at = models.DateTimeField(auto_now_add=True)
    called_at = models.DateTimeField(null=True, blank=True)
    served_at = models.DateTimeField(null=True, blank=True)

    objects = TicketQuerySet.as_manager()

    class Meta:
        ordering = ['created_at']
        constraints = [
            # A displayed number cannot be assigned twice in the same institution queue.
            models.UniqueConstraint(fields=['institution', 'queue_date', 'number'], name='unique_daily_institution_ticket_number'),
            # A citizen may have one active ticket per institution.
            models.UniqueConstraint(
                fields=['user', 'institution'],
                condition=Q(status__in=['waiting', 'called']),
                name='one_active_ticket_per_user_institution',
            ),
        ]

    def __str__(self):
        return f"Ticket #{self.number} - {self.institution.name}"
