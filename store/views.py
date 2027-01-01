from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from .models import Product, Order, OrderItem



# Homepage with Product Search
def home(request):
    products = Product.objects.filter(is_available=True)

    search_query = request.GET.get('search', '')

    if search_query:
        products = products.filter(
            name__icontains=search_query
        )

    return render(request, 'store/home.html', {
        'products': products,
        'search_query': search_query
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

    selected_size = request.POST.get('size', '').strip()

    # Check whether size is required
    if product.sizes:
        if not selected_size:
            messages.error(request, 'Please select a size.')
            return redirect('product_detail', product_id=product.id)

        if selected_size not in product.sizes:
            messages.error(request, 'Invalid size selected.')
            return redirect('product_detail', product_id=product.id)

    cart_items = request.session.get('cart', {})

    cart_key = f"{product.id}_{selected_size or 'no_size'}"

    current_quantity = cart_items.get(cart_key, 0)

    if current_quantity >= product.stock:
        messages.error(request, 'Insufficient stock.')
        return redirect('product_detail', product_id=product.id)

    cart_items[cart_key] = current_quantity + 1

    request.session['cart'] = cart_items
    request.session.modified = True

    return redirect('cart')


# Display cart
@login_required
def cart(request):
    cart_items = request.session.get('cart', {})

    # Convert old cart entries to the new format
    updated_cart = {}

    for cart_key, quantity in cart_items.items():
        if '_' not in cart_key:
            cart_key = f"{cart_key}_no_size"

        updated_cart[cart_key] = quantity

    request.session['cart'] = updated_cart
    request.session.modified = True

    items = []
    total = 0

    for cart_key, quantity in updated_cart.items():
        product_id, selected_size = cart_key.split('_', 1)

        if selected_size == 'no_size':
            selected_size = ''

        product = get_object_or_404(Product, id=product_id)

        subtotal = product.price * quantity
        total += subtotal

        items.append({
            'product': product,
            'quantity': quantity,
            'size': selected_size,
            'subtotal': subtotal,
            'cart_key': cart_key
        })

    return render(request, 'store/cart.html', {
        'items': items,
        'total': total
    })



# Remove product from cart

@login_required
def remove_from_cart(request, cart_key):
    if request.method == 'POST':
        cart_items = request.session.get('cart', {})

        cart_items.pop(cart_key, None)

        request.session['cart'] = cart_items
        request.session.modified = True

    return redirect('cart')


@login_required
def update_cart(request, cart_key):
    if request.method == 'POST':

        cart_items = request.session.get('cart', {})
        action = request.POST.get('action')

        if cart_key in cart_items:

            product_id, selected_size = cart_key.split('_', 1)

            product = get_object_or_404(
                Product,
                id=product_id,
                is_available=True
            )

            if action == 'increase':

                if cart_items[cart_key] < product.stock:
                    cart_items[cart_key] += 1
                else:
                    messages.error(request, 'Insufficient stock.')

            elif action == 'decrease':

                if cart_items[cart_key] > 1:
                    cart_items[cart_key] -= 1

        request.session['cart'] = cart_items
        request.session.modified = True

    return redirect('cart')


@login_required
def checkout(request):
    cart_items = request.session.get('cart', {})

    if not cart_items:
        return redirect('cart')

    items = []
    total = 0

    for cart_key, quantity in cart_items.items():

        product_id, selected_size = cart_key.split('_', 1)

        if selected_size == 'no_size':
            selected_size = ''

        product = get_object_or_404(
            Product,
            id=product_id,
            is_available=True
        )

        items.append({
            'product': product,
            'quantity': quantity,
            'size': selected_size,
            'cart_key': cart_key,
            'subtotal': product.price * quantity
        })

        total += product.price * quantity

    if request.method == 'POST':

        with transaction.atomic():

            # Check total stock across all sizes
            stock_required = {}

            for item in items:
                product_id = item['product'].id

                stock_required[product_id] = (
                    stock_required.get(product_id, 0)
                    + item['quantity']
                )

            for product_id, required in stock_required.items():

                product = Product.objects.select_for_update().get(
                    id=product_id
                )

                if required > product.stock:
                    messages.error(
                        request,
                        f"Insufficient stock for {product.name}"
                    )
                    return redirect('cart')

            # Create order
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

            # Save order items with selected sizes
            for item in items:

                product = Product.objects.get(
                    id=item['product'].id
                )

                OrderItem.objects.create(
                    order=order,
                    product=product,
                    product_name=product.name,
                    size=item['size'],
                    price=product.price,
                    quantity=item['quantity']
                )

            # Reduce stock
            for product_id, required in stock_required.items():

                product = Product.objects.get(id=product_id)

                product.stock -= required
                product.save()

        request.session['cart'] = {}
        request.session['last_order_id'] = order.id

        messages.success(
            request,
            'Your order has been placed successfully!'
        )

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