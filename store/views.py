from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from .models import Product, Order, OrderItem


# Homepage
def home(request):
    products = Product.objects.filter(is_available=True)

    return render(request, 'store/home.html', {
        'products': products
    })


# Product details
def product_detail(request, product_id):
    product = get_object_or_404(
        Product,
        id=product_id,
        is_available=True
    )

    return render(request, 'store/product_detail.html', {
        'product': product
    })


# Add product to cart
@login_required
def add_to_cart(request, product_id):
    product = get_object_or_404(
        Product,
        id=product_id,
        is_available=True
    )

    cart = request.session.get('cart', {})
    product_id = str(product.id)

    cart[product_id] = cart.get(product_id, 0) + 1

    request.session['cart'] = cart
    request.session.modified = True

    return redirect('cart')


# Display cart
@login_required
def cart(request):
    cart_items = request.session.get('cart', {})
    products = Product.objects.filter(id__in=cart_items.keys())

    items = []
    total = 0

    for product in products:
        quantity = cart_items.get(str(product.id), 0)
        subtotal = product.price * quantity
        total += subtotal

        items.append({
            'product': product,
            'quantity': quantity,
            'subtotal': subtotal
        })

    return render(request, 'store/cart.html', {
        'items': items,
        'total': total
    })


# Remove product from cart
@login_required
def remove_from_cart(request, product_id):
    if request.method == 'POST':
        cart_items = request.session.get('cart', {})
        cart_items.pop(str(product_id), None)
        request.session['cart'] = cart_items

    return redirect('cart')

@login_required
def update_cart(request, product_id):
    if request.method == 'POST':
        cart_items = request.session.get('cart', {})
        product_id = str(product_id)

        action = request.POST.get('action')

        if product_id in cart_items:
            if action == 'increase':
                product = get_object_or_404(
                    Product,
                    id=product_id,
                    is_available=True
                )

                if cart_items[product_id] < product.stock:
                    cart_items[product_id] += 1

            elif action == 'decrease':
                if cart_items[product_id] > 1:
                    cart_items[product_id] -= 1

        request.session['cart'] = cart_items
        request.session.modified = True

    return redirect('cart')



@login_required
def checkout(request):
    cart_items = request.session.get('cart', {})

    if not cart_items:
        return redirect('cart')

    products = Product.objects.filter(
        id__in=cart_items.keys(),
        is_available=True
    )

    items = []
    total = 0

    for product in products:
        quantity = cart_items.get(str(product.id), 0)
        subtotal = product.price * quantity
        total += subtotal

        items.append({
            'product': product,
            'quantity': quantity,
            'subtotal': subtotal
        })

    if request.method == 'POST':
        with transaction.atomic():

            # Check product stock
            for item in items:
                product = Product.objects.select_for_update().get(
                    id=item['product'].id
                )

                if item['quantity'] > product.stock:
                    messages.error(
                        request,
                        f"Insufficient stock for {product.name}"
                    )
                    return redirect('cart')

            # Save order details
            order = Order.objects.create(
                user=request.user,
                customer_name=request.POST.get('customer_name'),
                email=request.POST.get('email'),
                phone=request.POST.get('phone'),
                address=request.POST.get('address'),
                city=request.POST.get('city'),
                pincode=request.POST.get('pincode'),
                total_amount=total
            )

            # Save order items and reduce stock
            for item in items:
                product = Product.objects.get(id=item['product'].id)

                OrderItem.objects.create(
                    order=order,
                    product=product,
                    product_name=product.name,
                    price=product.price,
                    quantity=item['quantity']
                )

                product.stock -= item['quantity']
                product.save()

        request.session['cart'] = {}
        request.session['last_order_id'] = order.id

        messages.success(request, 'Your order has been placed successfully!')
        return redirect('order_success')

    return render(request, 'store/checkout.html', {
        'items': items,
        'total': total
    })

@login_required
def order_success(request):
    order_id = request.session.get('last_order_id')

    if not order_id:
        return redirect('home')

    order = get_object_or_404(Order, id=order_id)

    return render(request, 'store/order_success.html', {
        'order': order
    })
@login_required
def my_orders(request):
    orders = Order.objects.filter(
        user=request.user
    ).order_by('-created_at')

    return render(request, 'store/my_orders.html', {
        'orders': orders
    })