import { createFileRoute, useRouter } from "@tanstack/react-router"
import { useEffect, useState } from "react"
import { getUser } from "@/lib/auth"

import { AppShell } from "@/components/app-shell"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import apiFetch from "@/lib/api"
import type { Product } from "@/lib/types"
import { StatusBadge } from "@/components/status-badge"

export const Route = createFileRoute("/products")({ component: ProductsPage })

const emptyForm = {
  name: "",
  category: "",
  unit: "",
  price: 0,
  price_per_ton: 0,
  load_label: "",
  load_quantity: 0,
  load_price: 0,
  description: "",
  is_available: true,
}

function effectiveLoadPrice(p: Pick<Product, "load_price" | "load_quantity" | "price">) {
  if (p.load_price) return p.load_price
  if (p.load_quantity) return p.load_quantity * p.price
  return 0
}

function ProductsPage() {
  const [products, setProducts] = useState<Product[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showModal, setShowModal] = useState(false)
  const [editing, setEditing] = useState<Product | null>(null)
  const [form, setForm] = useState(emptyForm)
  const [saving, setSaving] = useState(false)

  function load() {
    setLoading(true)
    setError(null)
    apiFetch<Product[]>("/api/v1/products")
      .then(setProducts)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load"))
      .finally(() => setLoading(false))
  }

  const router = useRouter()

  useEffect(() => {
    if (getUser().role === "manager") {
      router.navigate({ to: "/dashboard" })
      return
    }
    load()
  }, [])

  function openAdd() {
    setEditing(null)
    setForm(emptyForm)
    setShowModal(true)
  }

  function openEdit(p: Product) {
    setEditing(p)
    setForm({
      name: p.name,
      category: p.category,
      unit: p.unit,
      price: p.price,
      price_per_ton: p.price_per_ton,
      load_label: p.load_label,
      load_quantity: p.load_quantity,
      load_price: p.load_price,
      description: p.description,
      is_available: p.is_available,
    })
    setShowModal(true)
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    try {
      const body = JSON.stringify(form)
      if (editing) {
        await apiFetch(`/api/v1/products/${editing.id}`, { method: "PATCH", body })
      } else {
        await apiFetch("/api/v1/products", { method: "POST", body })
      }
      setShowModal(false)
      load()
    } catch {
      alert("Failed to save product")
    } finally {
      setSaving(false)
    }
  }

  async function toggleAvailable(p: Product) {
    try {
      await apiFetch(`/api/v1/products/${p.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_available: !p.is_available }),
      })
      load()
    } catch {
      alert("Failed to update product")
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold">Products</h1>
          <Button onClick={openAdd}>Add Product</Button>
        </div>

        {loading ? (
          <div className="space-y-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-12 rounded-xl" />
            ))}
          </div>
        ) : error ? (
          <div className="flex flex-col gap-3 py-12">
            <p className="text-destructive">{error}</p>
            <Button onClick={load} variant="outline">
              Retry
            </Button>
          </div>
        ) : products.length === 0 ? (
          <div className="py-16 text-center text-muted-foreground">
            No products yet. Add your first material.
          </div>
        ) : (
          <Card>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Name</TableHead>
                    <TableHead>Category</TableHead>
                    <TableHead>Unit</TableHead>
                    <TableHead>Unit Price</TableHead>
                    <TableHead>Per Ton</TableHead>
                    <TableHead>Load</TableHead>
                    <TableHead>Load Price</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {products.map((p) => {
                    const loadPrice = effectiveLoadPrice(p)
                    return (
                    <TableRow key={p.id}>
                      <TableCell className="font-medium">{p.name}</TableCell>
                      <TableCell>{p.category}</TableCell>
                      <TableCell>{p.unit || "\u2014"}</TableCell>
                      <TableCell>{"\u20b9"}{p.price}</TableCell>
                      <TableCell>{p.price_per_ton ? "\u20b9" + p.price_per_ton : "\u2014"}</TableCell>
                      <TableCell>{p.load_label || "\u2014"}</TableCell>
                      <TableCell>{loadPrice ? "\u20b9" + loadPrice : "\u2014"}</TableCell>
                      <TableCell>
                        <StatusBadge active={p.is_available} activeLabel="Available" inactiveLabel="Unavailable" />
                      </TableCell>
                      <TableCell className="space-x-2">
                        <Button size="xs" variant="outline" onClick={() => openEdit(p)}>
                          Edit
                        </Button>
                        <Button size="xs" variant="ghost" onClick={() => toggleAvailable(p)}>
                          {p.is_available ? "Disable" : "Enable"}
                        </Button>
                      </TableCell>
                    </TableRow>
                    )
                  })}
                </TableBody>
              </Table>
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/20 p-4">
          <Card className="max-h-[90vh] w-full max-w-lg overflow-y-auto">
            <CardHeader>
              <CardTitle>{editing ? "Edit Product" : "Add Product"}</CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSave} className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="name">Name</Label>
                  <Input
                    id="name"
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    required
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="category">Category</Label>
                  <Input
                    id="category"
                    value={form.category}
                    onChange={(e) => setForm({ ...form, category: e.target.value })}
                    placeholder="e.g. M-Sand, Aggregate, Bricks, Cement, WMM"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="unit">Unit</Label>
                  <Input
                    id="unit"
                    value={form.unit}
                    onChange={(e) => setForm({ ...form, unit: e.target.value })}
                    placeholder="e.g. 1 unit (4.5 ton), 1 bag (50 kg), 1 brick"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-2">
                    <Label htmlFor="price">Price per unit (INR)</Label>
                    <Input
                      id="price"
                      type="number"
                      step="0.01"
                      value={form.price}
                      onChange={(e) => setForm({ ...form, price: Number(e.target.value) })}
                      required
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="price_per_ton">Price per ton (INR, optional)</Label>
                    <Input
                      id="price_per_ton"
                      type="number"
                      step="0.01"
                      value={form.price_per_ton}
                      onChange={(e) => setForm({ ...form, price_per_ton: Number(e.target.value) })}
                    />
                  </div>
                </div>
                <p className="-mt-2 text-xs text-muted-foreground">
                  Leave price per ton as 0 for products sold by bag, brick or piece (e.g. Cement, Bricks).
                </p>
                <div className="space-y-2">
                  <Label htmlFor="load_label">Load Label</Label>
                  <Input
                    id="load_label"
                    value={form.load_label}
                    onChange={(e) => setForm({ ...form, load_label: e.target.value })}
                    placeholder="e.g. 1 tipper load (300 CFT), 1 truck load (200 bags)"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-2">
                    <Label htmlFor="load_quantity">Quantity per load</Label>
                    <Input
                      id="load_quantity"
                      type="number"
                      step="1"
                      min="0"
                      value={form.load_quantity}
                      onChange={(e) => setForm({ ...form, load_quantity: Number(e.target.value) })}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="load_price">Load Price (INR, optional)</Label>
                    <Input
                      id="load_price"
                      type="number"
                      step="0.01"
                      min="0"
                      value={form.load_price}
                      onChange={(e) => setForm({ ...form, load_price: Number(e.target.value) })}
                    />
                  </div>
                </div>
                <p className="-mt-2 text-xs text-muted-foreground">
                  If load price is 0, it is calculated automatically as quantity per load × unit price.
                </p>
                <div className="space-y-2">
                  <Label htmlFor="description">Description</Label>
                  <Textarea
                    id="description"
                    value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                  />
                </div>
                <div className="flex items-center gap-2">
                  <input
                    id="is_available"
                    type="checkbox"
                    checked={form.is_available}
                    onChange={(e) => setForm({ ...form, is_available: e.target.checked })}
                  />
                  <Label htmlFor="is_available">Available for sale</Label>
                </div>
                <div className="flex justify-between gap-2">
                  <Button type="button" variant="outline" onClick={() => setShowModal(false)}>
                    Cancel
                  </Button>
                  <Button type="submit" disabled={saving || !form.name}>
                    {saving ? "Saving..." : editing ? "Update" : "Add"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  )
}
