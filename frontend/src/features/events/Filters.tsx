import { useState, type FormEvent } from "react";
import { Search, MapPin, Tag, SlidersHorizontal } from "lucide-react";
import { paise } from "../../lib/display";

export function Filters({
  params,
  apply,
  categories,
}: {
  params: URLSearchParams;
  apply: (params: URLSearchParams) => void;
  categories: string[];
}) {
  const [error, setError] = useState("");
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const query = new URLSearchParams();
    for (const [key, value] of new FormData(e.currentTarget)) {
      const input = String(value).trim();
      if (input) query.set(key, input);
    }
    const from = query.get("date_from"),
      to = query.get("date_to"),
      min = query.get("min_price"),
      max = query.get("max_price");
    if (from && to && from > to)
      return setError("From date must be on or before the end date.");
    if (min && max && paise(min) > paise(max))
      return setError("Minimum price must be at most the maximum price.");
    setError("");
    apply(query);
  }
  return (
    <form className="filters" onSubmit={submit}>
      <div className="filter-main">
        <div>
          <Search />
          <input
            aria-label="Event name"
            placeholder="Search by event name"
            name="name"
            defaultValue={params.get("name") ?? ""}
          />
        </div>
        <div>
          <MapPin />
          <input
            aria-label="Venue"
            placeholder="Venue"
            name="venue"
            defaultValue={params.get("venue") ?? ""}
          />
        </div>
        <div>
          <Tag />
          <input
            aria-label="Category"
            placeholder="All categories"
            list="categories"
            name="category"
            defaultValue={params.get("category") ?? ""}
          />
          <datalist id="categories">
            {categories.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </div>
      </div>
      <details
        open={["date_from", "date_to", "min_price", "max_price"].some((key) =>
          params.has(key),
        )}
      >
        <summary>
          <SlidersHorizontal size={17} />
          Date &amp; price
        </summary>
        <div className="ranges">
          {Object.entries({
            date_from: "From (UTC)",
            date_to: "To (UTC)",
            min_price: "Min price",
            max_price: "Max price",
          }).map(([key, label]) => (
            <label key={key}>
              {label}
              <input
                name={key}
                defaultValue={params.get(key) ?? ""}
                {...(key.startsWith("date")
                  ? { type: "date" }
                  : {
                      inputMode: "decimal",
                      pattern: "[0-9]+([.][0-9]{1,2})?",
                      placeholder: "₹0.00",
                      title:
                        "Use a nonnegative price with up to two decimal places",
                    })}
              />
            </label>
          ))}
        </div>
      </details>
      <div className="actions">
        <button
          type="button"
          onClick={(e) => {
            e.currentTarget.form?.reset();
            setError("");
            apply(new URLSearchParams());
          }}
        >
          Clear Filters
        </button>
        <button className="primary">Apply Filters</button>
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </form>
  );
}
