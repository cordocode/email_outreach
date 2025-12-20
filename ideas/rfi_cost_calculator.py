"""
================================================================================
RFI ADMINISTRATIVE COST CALCULATOR FOR MID-SIZED GENERAL CONTRACTORS
================================================================================

PURPOSE:
    Calculate the annual administrative cost a GC spends processing RFIs
    (Requests for Information) based on their company size.

WHAT THIS MEASURES:
    - GC-side admin time ONLY: receive, log, route, track, relay response
    - Does NOT include architect/engineer response time
    - Does NOT include delay costs or rework

DATA SOURCES:
    - 17.2 RFIs per $1M: Navigant Construction Forum (2013), mid-market segment
    - 2.5 hours per RFI: Conservative estimate for GC admin tasks
    - PM Salary: Bureau of Labor Statistics median (~$107k), adjustable

================================================================================
"""


# ==============================================================================
# INPUT VARIABLES - CHANGE THESE
# ==============================================================================

# These are the two data points you'll have from LinkedIn/prospecting
EMPLOYEE_COUNT = 100              # Number of employees (used as fallback)
ANNUAL_REVENUE = 15_000_000       # Total annual revenue in dollars

# Industry standard values - adjust if needed
PM_ANNUAL_SALARY = 100_000        # Project Manager salary (dollars/year)
WORKING_HOURS_PER_YEAR = 2000     # Standard work hours (50 weeks × 40 hours)


# ==============================================================================
# FIXED CONSTANTS - DON'T CHANGE THESE (research-backed)
# ==============================================================================

RFIS_PER_MILLION = 17.2           # Navigant study: mid-market projects ($5M-$50M)
HOURS_PER_RFI = 2.5               # GC admin time: receive, log, route, track, relay


# ==============================================================================
# FALLBACK LOGIC - When revenue is missing
# ==============================================================================

# Industry benchmark: ~$150k-$200k revenue per employee for mid-sized GCs
REVENUE_PER_EMPLOYEE = 175_000    # Conservative midpoint estimate


# ==============================================================================
# THE CALCULATION
# ==============================================================================

def calculate_rfi_cost(employee_count=None, annual_revenue=None):
    """
    Calculate annual RFI administrative cost for a GC.
    
    Args:
        employee_count: Number of employees (optional, used as fallback)
        annual_revenue: Annual revenue in dollars (preferred input)
    
    Returns:
        dict with all calculated values
    """
    
    # -------------------------------------------------------------------------
    # STEP 1: Determine revenue (use actual or estimate from employee count)
    # -------------------------------------------------------------------------
    
    if annual_revenue and annual_revenue > 0:
        revenue = annual_revenue
        revenue_source = "PROVIDED"
    elif employee_count and employee_count > 0:
        revenue = employee_count * REVENUE_PER_EMPLOYEE
        revenue_source = "ESTIMATED FROM EMPLOYEE COUNT"
    else:
        raise ValueError("Need either employee_count or annual_revenue")
    
    
    # -------------------------------------------------------------------------
    # STEP 2: Calculate RFI volume
    # -------------------------------------------------------------------------
    
    revenue_in_millions = revenue / 1_000_000
    annual_rfis = revenue_in_millions * RFIS_PER_MILLION
    
    
    # -------------------------------------------------------------------------
    # STEP 3: Calculate hours spent on RFIs
    # -------------------------------------------------------------------------
    
    annual_rfi_hours = annual_rfis * HOURS_PER_RFI
    
    
    # -------------------------------------------------------------------------
    # STEP 4: Calculate cost
    # -------------------------------------------------------------------------
    
    pm_hourly_rate = PM_ANNUAL_SALARY / WORKING_HOURS_PER_YEAR
    annual_rfi_cost = annual_rfi_hours * pm_hourly_rate
    
    
    # -------------------------------------------------------------------------
    # STEP 5: Package results
    # -------------------------------------------------------------------------
    
    return {
        "revenue": revenue,
        "revenue_source": revenue_source,
        "revenue_in_millions": revenue_in_millions,
        "annual_rfis": annual_rfis,
        "hours_per_rfi": HOURS_PER_RFI,
        "annual_rfi_hours": annual_rfi_hours,
        "pm_hourly_rate": pm_hourly_rate,
        "annual_rfi_cost": annual_rfi_cost,
    }


# ==============================================================================
# RUN THE CALCULATION
# ==============================================================================

if __name__ == "__main__":
    
    results = calculate_rfi_cost(
        employee_count=EMPLOYEE_COUNT,
        annual_revenue=ANNUAL_REVENUE
    )
    
    
    # ==========================================================================
    # PRINT RESULTS
    # ==========================================================================
    
    print("\n")
    print("=" * 70)
    print("RFI ADMINISTRATIVE COST CALCULATION")
    print("=" * 70)
    
    print("\n--- INPUTS ---")
    print(f"  Annual Revenue:        ${results['revenue']:,.0f} ({results['revenue_source']})")
    print(f"  PM Annual Salary:      ${PM_ANNUAL_SALARY:,.0f}")
    print(f"  PM Hourly Rate:        ${results['pm_hourly_rate']:.2f}/hr")
    
    print("\n--- CALCULATION ---")
    print(f"  Revenue in Millions:   ${results['revenue_in_millions']:.1f}M")
    print(f"  × RFIs per $1M:        {RFIS_PER_MILLION}")
    print(f"  = Annual RFIs:         {results['annual_rfis']:.0f} RFIs/year")
    print(f"")
    print(f"  Annual RFIs:           {results['annual_rfis']:.0f}")
    print(f"  × Hours per RFI:       {HOURS_PER_RFI}")
    print(f"  = Annual RFI Hours:    {results['annual_rfi_hours']:.0f} hours/year")
    print(f"")
    print(f"  Annual RFI Hours:      {results['annual_rfi_hours']:.0f}")
    print(f"  × PM Hourly Rate:      ${results['pm_hourly_rate']:.2f}")
    
    print("\n" + "=" * 70)
    print(f"  ANNUAL RFI ADMIN COST: ${results['annual_rfi_cost']:,.0f}")
    print("=" * 70)
    
    
    # ==========================================================================
    # SIMPLIFIED FORMULA FOR REFERENCE
    # ==========================================================================
    
    cost_per_million = RFIS_PER_MILLION * HOURS_PER_RFI * (PM_ANNUAL_SALARY / WORKING_HOURS_PER_YEAR)
    
    print("\n--- SIMPLIFIED FORMULA ---")
    print(f"  Annual RFI Cost = Revenue ($M) × ${cost_per_million:,.0f}")
    print(f"  Example: ${results['revenue_in_millions']:.1f}M × ${cost_per_million:,.0f} = ${results['annual_rfi_cost']:,.0f}")
    print("\n")
