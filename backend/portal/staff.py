"""The staff home page of the admin."""
from django.contrib import admin as dj_admin
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.models import User
from django.db.models import Count, Sum
from django.shortcuts import render
from django.utils import timezone

from claims.models import Claim
from insurance.models import AgentRequest, Payment, Policy


@staff_member_required
def admin_analytics_view(request):
    if not request.user.is_superuser:
        return dj_admin.site.index(request)

    actionable = Claim.objects.filter(status__in=Claim.ACTIONABLE)
    claim_counts = Claim.objects.values('status').annotate(total=Count('id')).order_by('status')
    policy_counts = (Policy.objects.values('product__product_type')
                     .annotate(total=Count('id')).order_by('-total'))
    pending_policies = Policy.objects.filter(status='PENDING_APPROVAL')

    return render(request, 'portal/admin_analytics.html', {
        **dj_admin.site.each_context(request),
        'total_users': User.objects.count(),
        'total_revenue': int(Payment.objects.filter(status='SUCCESS').aggregate(s=Sum('amount'))['s'] or 0),
        'policies_sold_today': Policy.objects.filter(start_date=timezone.localdate()).count(),
        'pending_claims_count': actionable.count(),
        'pending_policy_approvals': pending_policies.count(),
        'total_agent_requests': AgentRequest.objects.count(),
        'claim_labels': [c['status'].replace('_', ' ').title() for c in claim_counts],
        'claim_data': [c['total'] for c in claim_counts],
        'policy_labels': [p['product__product_type'].title() for p in policy_counts],
        'policy_data': [p['total'] for p in policy_counts],
        'pending_policies': pending_policies.select_related('user', 'product').order_by('-start_date')[:5],
        'pending_claims': actionable.select_related('policy__user', 'policy__product').order_by('-date_filed')[:5],
    })
